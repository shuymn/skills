#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

try:
    from compression import zstd
except ImportError:
    zstd = None


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "reframe" / "scripts" / "slice_session.py"


def load_slicer():
    spec = importlib.util.spec_from_file_location("slice_session", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


slicer = load_slicer()


def stamp(minute: int) -> str:
    return f"2026-01-02T03:{minute:02d}:00.000Z"


class SliceSessionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve() / "home"
        self.repo = self.home / "src" / "demo"
        (self.repo / ".git").mkdir(parents=True)
        self.clock = 1_800_000_000

    def tick(self) -> int:
        self.clock += 60
        return self.clock

    def run_cli(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
            check=False,
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def cli_json(self, *args: object):
        result = self.run_cli(*args, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def listed_ids(self, *args: object) -> list[str]:
        return [row["id"] for row in self.cli_json("list", *args)]

    def sliced_texts(self, *args: object) -> list[tuple[str, str]]:
        view = self.cli_json("slice", *args, "--head", 50, "--tail", 0)
        return [(entry["role"], entry["text"]) for entry in view["initial_window"]]

    def sliced_meta(self, *args: object) -> list[dict[str, str]]:
        view = self.cli_json("slice", *args, "--head", 50, "--tail", 0)
        return [entry["meta"] for entry in view["initial_window"] if entry["role"] == "delegation"]

    def write_jsonl(self, path: Path, records: list[dict[str, object]], *, compress: bool = False) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = "".join(json.dumps(record) + "\n" for record in records).encode()
        path.write_bytes(zstd.compress(data) if compress else data)
        modified = self.tick()
        os.utime(path, (modified, modified))
        return path

    def t3_database(self) -> sqlite3.Connection:
        path = self.home / ".t3" / "userdata" / "statev2.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        self.addCleanup(connection.close)
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projection_projects (project_id TEXT PRIMARY KEY, workspace_root TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS orchestration_v2_projection_threads (
              thread_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL,
              updated_at TEXT NOT NULL, deleted_at TEXT, payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orchestration_v2_projection_messages (
              message_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, run_id TEXT, role TEXT NOT NULL,
              created_at TEXT NOT NULL, payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orchestration_v2_projection_runs (
              run_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orchestration_v2_projection_subagents (
              subagent_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, run_id TEXT, child_thread_id TEXT,
              started_at TEXT, updated_at TEXT NOT NULL, payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orchestration_v2_projection_provider_threads (
              provider_thread_id TEXT PRIMARY KEY, thread_id TEXT, payload_json TEXT NOT NULL
            );
            """
        )
        connection.execute("INSERT OR IGNORE INTO projection_projects VALUES ('project-demo', ?)", (str(self.repo),))
        connection.commit()
        return connection

    def t3_thread(
        self,
        connection: sqlite3.Connection,
        thread_id: str,
        *,
        payload: dict[str, object] | None = None,
        deleted: bool = False,
        messages: tuple[tuple[str, str, dict[str, object]], ...] = (),
    ) -> None:
        updated = datetime.fromtimestamp(self.tick(), UTC).isoformat()
        connection.execute(
            "INSERT INTO orchestration_v2_projection_threads VALUES (?, 'project-demo', ?, ?, ?, ?)",
            (thread_id, f"Title of {thread_id}", updated, updated if deleted else None, json.dumps(payload or {})),
        )
        for index, (role, text, extra) in enumerate(messages):
            connection.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f"{thread_id}-{index}",
                    thread_id,
                    extra.get("runId"),
                    role,
                    stamp(index),
                    json.dumps({"text": text, **extra}),
                ),
            )
        connection.commit()

    def t3_run(self, connection: sqlite3.Connection, run_id: str, thread_id: str, status: str) -> None:
        connection.execute("INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?)", (run_id, thread_id, status))
        connection.commit()

    def t3_subagent(
        self,
        connection: sqlite3.Connection,
        thread_id: str,
        minute: int,
        payload: dict[str, object],
        *,
        run_id: str | None = None,
    ) -> None:
        connection.execute(
            "INSERT INTO orchestration_v2_projection_subagents VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                f"{thread_id}-subagent-{minute}",
                thread_id,
                run_id,
                payload.get("childThreadId"),
                stamp(minute),
                stamp(minute),
                json.dumps(payload),
            ),
        )
        connection.commit()

    def t3_provider_thread(self, connection: sqlite3.Connection, native_id: str, thread_id: str) -> None:
        connection.execute(
            "INSERT INTO orchestration_v2_projection_provider_threads VALUES (?, ?, ?)",
            (f"provider-thread:{native_id}", thread_id, json.dumps({"nativeThreadRef": {"nativeId": native_id}})),
        )
        connection.commit()

    def claude_session(
        self,
        session_id: str,
        records: list[dict[str, object]],
        *,
        cwd: Path | None = None,
        entrypoint: str = "cli",
    ) -> Path:
        shared = {"cwd": str(cwd or self.repo), "entrypoint": entrypoint, "sessionId": session_id}
        stamped = [
            {**shared, "timestamp": stamp(index), **record} if record["type"] in ("user", "assistant") else record
            for index, record in enumerate(records)
        ]
        return self.write_jsonl(self.home / ".claude" / "projects" / "-demo" / f"{session_id}.jsonl", stamped)


def claude_user(content: object, **extra: object) -> dict[str, object]:
    return {"type": "user", "message": {"role": "user", "content": content}, **extra}


def claude_assistant(*blocks: dict[str, object], model: str = "claude-test", **extra: object) -> dict[str, object]:
    return {"type": "assistant", "message": {"role": "assistant", "model": model, "content": list(blocks)}, **extra}


def text_block(text: str) -> dict[str, object]:
    return {"type": "text", "text": text}


def codex_message(role: str, texts: list[str], kinds: list[str] | None = None, **extra: object) -> dict[str, object]:
    item_type = "output_text" if role == "assistant" else "input_text"
    payload: dict[str, object] = {
        "type": "message",
        "role": role,
        "content": [{"type": item_type, "text": text} for text in texts],
        **extra,
    }
    if kinds is not None:
        payload["internal_chat_message_metadata_passthrough"] = {"content_item_kinds": kinds}
    return {"type": "response_item", "timestamp": stamp(0), "payload": payload}


def antigravity_step(index: int, kind: str, **fields: object) -> dict[str, object]:
    return {"step_index": index, "type": kind, "status": "DONE", "created_at": stamp(index), **fields}


def tool_use(name: str, **arguments: object) -> dict[str, object]:
    return {"type": "tool_use", "id": f"tool-{name}", "name": name, "input": arguments}


class T3SourceTest(SliceSessionTestCase):
    HUMAN = {"createdBy": "user"}
    AGENT = {"createdBy": "agent"}

    def test_lists_root_threads_and_keeps_every_human_and_assistant_message(self) -> None:
        connection = self.t3_database()
        self.t3_thread(
            connection,
            "thread-root-0001",
            payload={"worktreePath": None},
            messages=(
                ("user", "Design the cache layer", self.HUMAN),
                ("assistant", "Interim note", self.AGENT),
                ("assistant", "Final design answer", self.AGENT),
                ("user", "Background command finished", {**self.AGENT, "notification": {"source": {}}}),
                ("user", "Worker finished", {**self.AGENT, "delegatedCompletion": {}}),
                ("user", "/compact", {**self.HUMAN, "idleCompaction": "onReturn"}),
                ("user", "Brief from another agent", {**self.AGENT, "creationSource": "mcp"}),
                ("user", "Keep it single-node", self.HUMAN),
                ("assistant", "Agreed", self.AGENT),
            ),
        )
        self.t3_thread(connection, "thread-deleted-01", deleted=True, messages=(("user", "gone", self.HUMAN),))

        rows = self.cli_json("list")

        self.assertEqual([row["id"] for row in rows], ["thread-root-0001"])
        self.assertEqual(
            {key: rows[0][key] for key in ("user_messages", "assistant_messages", "items", "session_kind")},
            {"user_messages": 2, "assistant_messages": 3, "items": 5, "session_kind": "root"},
        )
        self.assertEqual(rows[0]["workspaces"], [str(self.repo)])
        self.assertEqual(
            self.sliced_texts("thread-root-0001"),
            [
                ("user", "Design the cache layer"),
                ("assistant", "Interim note"),
                ("assistant", "Final design answer"),
                ("user", "Keep it single-node"),
                ("assistant", "Agreed"),
            ],
        )

    def test_child_threads_need_include_children_and_keep_the_orchestrator_brief(self) -> None:
        connection = self.t3_database()
        brief = {**self.AGENT, "creationSource": "mcp"}
        self.t3_thread(connection, "thread-root-0001", messages=(("user", "hi", self.HUMAN),))
        self.t3_thread(
            connection,
            "thread-child-0001",
            payload={"lineage": {"relationshipToParent": "subagent"}},
            messages=(("user", "Implement the cache", brief), ("assistant", "Cache done", self.AGENT)),
        )
        self.t3_thread(
            connection,
            "thread-remote-001",
            payload={"delegatedFrom": {"threadId": "elsewhere"}},
            messages=(("user", "Remote brief", brief),),
        )

        self.assertEqual(self.listed_ids(), ["thread-root-0001"])
        self.assertEqual(
            [(row["id"], row["session_kind"]) for row in self.cli_json("list", "--include-children")],
            [("thread-remote-001", "child"), ("thread-child-0001", "child"), ("thread-root-0001", "root")],
        )
        self.assertEqual(
            self.sliced_texts("thread-child-0001"), [("user", "Implement the cache"), ("assistant", "Cache done")]
        )
        self.assertIn("- Kind: child (delegated/subagent)", self.run_cli("slice", "thread-child-0001").stdout)

    def test_excludes_rolled_back_runs_and_keeps_cancelled_ones(self) -> None:
        connection = self.t3_database()
        self.t3_run(connection, "run-kept", "thread-root-0001", "completed")
        self.t3_run(connection, "run-cancelled", "thread-root-0001", "cancelled")
        self.t3_run(connection, "run-undone", "thread-root-0001", "rolled_back")
        self.t3_thread(
            connection,
            "thread-root-0001",
            messages=(
                ("user", "Kept question", {**self.HUMAN, "runId": "run-kept"}),
                ("assistant", "Kept answer", {**self.AGENT, "runId": "run-kept"}),
                ("user", "Undone question", {**self.HUMAN, "runId": "run-undone"}),
                ("assistant", "Undone answer", {**self.AGENT, "runId": "run-undone"}),
                ("user", "Cancelled question", {**self.HUMAN, "runId": "run-cancelled"}),
            ),
        )
        self.t3_subagent(connection, "thread-root-0001", 3, {"prompt": "Undone brief"}, run_id="run-undone")

        self.assertEqual(
            self.sliced_texts("thread-root-0001"),
            [("user", "Kept question"), ("assistant", "Kept answer"), ("user", "Cancelled question")],
        )

    def test_interleaves_delegation_briefs_by_time(self) -> None:
        connection = self.t3_database()
        self.t3_thread(
            connection,
            "thread-child-0001",
            payload={"lineage": {"relationshipToParent": "subagent"}, "worktreePath": "/worktrees/demo/t3-1"},
        )
        self.t3_thread(
            connection,
            "thread-root-0001",
            messages=(
                ("user", "Build the importer", self.HUMAN),
                ("assistant", "Delegating", self.AGENT),
                ("assistant", "Worker returned", self.AGENT),
                ("user", "Why add a retry queue?", self.HUMAN),
            ),
        )
        self.t3_subagent(
            connection,
            "thread-root-0001",
            2,
            {
                "title": "Importer worker",
                "origin": "app_owned",
                "driver": "codex",
                "model": "gpt-test",
                "childThreadId": "thread-child-0001",
                "prompt": "Implement the importer with a retry queue",
            },
        )
        self.t3_subagent(
            connection, "thread-root-0001", 1, {"origin": "provider_native", "prompt": "Explore the importer"}
        )

        self.assertEqual(
            self.sliced_texts("thread-root-0001"),
            [
                ("user", "Build the importer"),
                ("assistant", "Delegating"),
                ("delegation", "Explore the importer"),
                ("assistant", "Worker returned"),
                ("delegation", "Implement the importer with a retry queue"),
                ("user", "Why add a retry queue?"),
            ],
        )
        self.assertEqual(
            self.sliced_meta("thread-root-0001"),
            [
                {"origin": "provider_native"},
                {
                    "title": "Importer worker",
                    "origin": "app_owned",
                    "driver": "codex",
                    "model": "gpt-test",
                    "child": "thread-child-0001",
                    "worktree": "/worktrees/demo/t3-1",
                },
            ],
        )

    def test_renders_citation_links_as_quote_and_comment(self) -> None:
        connection = self.t3_database()
        link = "[Assistant quote](t3-citation://v1/env/thread/message?text=Pick+A+or+B&start=1&comment=Go+with+A)"
        self.t3_thread(connection, "thread-quote-001", messages=(("user", link, self.HUMAN),))

        self.assertEqual(self.sliced_texts("thread-quote-001"), [("user", "> Pick A or B\nGo with A")])


class ClaudeSourceTest(SliceSessionTestCase):
    def test_filters_sidechain_meta_tool_and_synthetic_records(self) -> None:
        self.claude_session(
            "c1a0de00-0000-4000-8000-000000000001",
            [
                {"type": "custom-title", "customTitle": "Parser refactor"},
                claude_user("Refactor the parser", origin={"kind": "human"}),
                claude_assistant(
                    {"type": "thinking", "thinking": "hidden reasoning"},
                    text_block("Plan: split lexer"),
                    tool_use("Bash", command="ls"),
                ),
                claude_user([{"type": "tool_result", "tool_use_id": "tool-1", "content": "tool output"}]),
                claude_user("sidechain prompt", isSidechain=True),
                claude_assistant(text_block("sidechain answer"), tool_use("Agent", prompt="nested"), isSidechain=True),
                claude_user("meta caveat", isMeta=True),
                claude_user("<command-name>/model</command-name>"),
                claude_user("<task-notification>done</task-notification>", origin={"kind": "task-notification"}),
                claude_user("background finished", origin={"kind": "task-notification"}),
                claude_user("<local-command-stdout>ok</local-command-stdout>"),
                claude_user("This session is being continued from a previous conversation.", isCompactSummary=True),
                claude_user("<system-reminder>\nnoise\n</system-reminder>\n\nUse a table-driven lexer"),
                claude_assistant(text_block("API Error"), model="<synthetic>"),
                claude_assistant(text_block("Interim: lexer table drafted")),
                claude_assistant(text_block("Done: table-driven lexer")),
            ],
        )

        rows = self.cli_json("list")

        self.assertEqual([(row["source"], row["title"]) for row in rows], [("claude", "Parser refactor")])
        self.assertEqual(
            self.sliced_texts("c1a0de00"),
            [
                ("user", "Refactor the parser"),
                ("assistant", "Plan: split lexer"),
                ("user", "Use a table-driven lexer"),
                ("assistant", "Interim: lexer table drafted"),
                ("assistant", "Done: table-driven lexer"),
            ],
        )

    def test_drops_replayed_uuid_records_and_keeps_compacted_history(self) -> None:
        question = claude_user("Original question", uuid="u-1")
        answer = claude_assistant(text_block("Original answer"), uuid="a-1")
        self.claude_session(
            "c1a0de00-0000-4000-8000-000000000002",
            [
                question,
                answer,
                claude_user("This session is being continued from a previous conversation.", isCompactSummary=True),
                claude_user("Follow-up", uuid="u-2"),
                {**question, "entrypoint": "claude-desktop", "parentUuid": "other"},
                {**answer, "entrypoint": "claude-desktop"},
                {**claude_user("Follow-up", uuid="u-2"), "promptId": "replayed"},
                claude_user("Follow-up", uuid="u-3"),
                claude_assistant(text_block("Final answer"), uuid="a-2"),
            ],
        )

        self.assertEqual(
            self.sliced_texts("c1a0de00"),
            [
                ("user", "Original question"),
                ("assistant", "Original answer"),
                ("user", "Follow-up"),
                ("user", "Follow-up"),
                ("assistant", "Final answer"),
            ],
        )

    def test_reads_a_record_containing_unicode_line_separators_as_one_line(self) -> None:
        path = self.home / ".claude" / "projects" / "-demo" / "c1a0de00-0000-4000-8000-000000000003.jsonl"
        path.parent.mkdir(parents=True)
        record = {"cwd": str(self.repo), "timestamp": stamp(0), **claude_user("first\u2028second\u2029third")}
        path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

        self.assertEqual(self.sliced_texts(path), [("user", "first\u2028second\u2029third")])

    def test_extracts_agent_and_delegate_task_briefs(self) -> None:
        self.claude_session(
            "c1a0de00-0000-4000-8000-000000000004",
            [
                claude_user("Audit the cache"),
                claude_assistant(
                    text_block("Fanning out"),
                    tool_use("Agent", description="Cache audit", subagent_type="Explore", prompt="Find cache writes"),
                    tool_use(
                        "mcp__t3-code__delegate_task",
                        title="Cache fix",
                        role="implementation",
                        target={"model": "gpt-test", "providerInstanceId": "codex"},
                        task="Add a lock around every cache write",
                    ),
                    tool_use("Task", description="Legacy name", prompt="Summarize the audit"),
                    tool_use("TaskCreate", subject="Not a delegation"),
                ),
            ],
        )

        self.assertEqual(
            self.sliced_texts("c1a0de00"),
            [
                ("user", "Audit the cache"),
                ("assistant", "Fanning out"),
                ("delegation", "Find cache writes"),
                ("delegation", "Add a lock around every cache write"),
                ("delegation", "Summarize the audit"),
            ],
        )
        self.assertEqual(
            self.sliced_meta("c1a0de00"),
            [
                {"tool": "Agent", "title": "Cache audit", "agent": "Explore"},
                {
                    "tool": "mcp__t3-code__delegate_task",
                    "title": "Cache fix",
                    "role": "implementation",
                    "model": "gpt-test",
                    "provider": "codex",
                },
                {"tool": "Task", "title": "Legacy name"},
            ],
        )

    def test_hides_t3_hosted_and_sdk_sessions_unless_selected(self) -> None:
        hosted = "c1a0de00-0000-4000-8000-0000000000a1"
        scripted = "c1a0de00-0000-4000-8000-0000000000a2"
        typed = "c1a0de00-0000-4000-8000-0000000000a3"
        self.claude_session(hosted, [claude_user("hosted prompt")], entrypoint="t3-code")
        self.claude_session(scripted, [claude_user("scripted prompt")], entrypoint="sdk-py")
        self.claude_session(typed, [claude_user("typed prompt")])

        self.assertEqual(self.listed_ids(), [typed, hosted])

        connection = self.t3_database()
        self.t3_thread(connection, "thread-root-0001", messages=(("user", "hi", {"createdBy": "user"}),))

        self.assertEqual(self.listed_ids(), ["thread-root-0001", typed])
        self.assertEqual(self.listed_ids("--source", "claude"), [typed, hosted])
        self.assertEqual(self.listed_ids("--source", "claude", "--include-children"), [typed, scripted, hosted])
        self.assertEqual(self.sliced_texts(hosted), [("user", "hosted prompt")])
        self.assertEqual(self.sliced_texts(scripted), [("user", "scripted prompt")])

    def test_marks_the_provider_session_of_a_t3_child_thread_as_child(self) -> None:
        worker = "c1a0de00-0000-4000-8000-0000000000b1"
        orchestrator = "c1a0de00-0000-4000-8000-0000000000b2"
        self.claude_session(worker, [claude_user("Implement the cache")], entrypoint="t3-code")
        self.claude_session(orchestrator, [claude_user("Plan the cache")], entrypoint="t3-code")
        connection = self.t3_database()
        self.t3_thread(connection, "thread-root-0001", messages=(("user", "Plan the cache", {"createdBy": "user"}),))
        self.t3_thread(connection, "thread-child-0001", payload={"lineage": {"relationshipToParent": "subagent"}})
        self.t3_provider_thread(connection, worker, "thread-child-0001")
        self.t3_provider_thread(connection, orchestrator, "thread-root-0001")

        self.assertEqual(self.listed_ids("--source", "claude"), [orchestrator])
        view = self.cli_json("slice", worker)
        self.assertEqual(
            (view["session"]["session_kind"], view["session"]["t3_thread"]), ("child", "thread-child-0001")
        )
        header = self.run_cli("slice", worker).stdout
        self.assertIn("- Kind: child (delegated/subagent)", header)
        self.assertIn("- Hosted by T3 thread: thread-child-0001", header)
        self.assertIn(
            "- Kind: root\n- Hosted by T3 thread: thread-root-0001", self.run_cli("slice", orchestrator).stdout
        )


@unittest.skipIf(zstd is None, "compression.zstd requires Python 3.14")
class CodexSourceTest(SliceSessionTestCase):
    SESSION_ID = "01a00000-0000-7000-8000-000000000001"

    def rollout(self, session_id: str, meta: dict[str, object], *records: dict[str, object]) -> Path:
        path = (
            self.home
            / ".codex"
            / "sessions"
            / "2026"
            / "01"
            / "02"
            / f"rollout-2026-01-02T03-00-00-{session_id}.jsonl.zst"
        )
        session_meta = {"type": "session_meta", "payload": {"id": session_id, "cwd": str(self.repo), **meta}}
        return self.write_jsonl(path, [session_meta, *records], compress=True)

    def function_call(self, name: str, **arguments: object) -> dict[str, object]:
        payload = {"type": "function_call", "name": name, "arguments": json.dumps(arguments)}
        return {"type": "response_item", "timestamp": stamp(1), "payload": payload}

    def test_reads_zstd_rollout_and_drops_harness_items(self) -> None:
        self.rollout(
            self.SESSION_ID,
            {"originator": "codex-tui", "source": "cli", "thread_source": "user"},
            codex_message("developer", ["You are Codex"]),
            codex_message(
                "user",
                ["# AGENTS.md instructions for /repo", "<environment_context>\n<cwd>/repo</cwd>"],
                ["agents_md.instructions", "environments.environment_context"],
            ),
            codex_message("user", ["Add retry to the fetcher"], ["user.text"]),
            {"type": "response_item", "payload": {"type": "reasoning", "summary": []}},
            self.function_call("shell", command="ls"),
            {"type": "response_item", "payload": {"type": "function_call_output", "output": "tool output"}},
            codex_message("assistant", ["Checking the fetcher"], phase="commentary"),
            codex_message("assistant", ["Added retry with backoff"], phase="final_answer"),
            codex_message("user", ["<environment_context>\n<cwd>/repo</cwd>"]),
            codex_message("user", ["Cap retries at three"]),
        )
        self.rollout("01a00000-0000-7000-8000-000000000002", {"source": {"subagent": {"other": "guardian"}}})
        self.rollout(
            "01a00000-0000-7000-8000-000000000003",
            {"source": "vscode", "thread_source": "subagent"},
            codex_message("user", ["child brief"], ["user.text"]),
        )

        rows = self.cli_json("list", "--repo", self.repo)

        self.assertEqual([(row["source"], row["id"]) for row in rows], [("codex", self.SESSION_ID)])
        self.assertEqual((rows[0]["user_messages"], rows[0]["assistant_messages"], rows[0]["items"]), (2, 2, 4))
        self.assertEqual(
            self.sliced_texts(self.SESSION_ID),
            [
                ("user", "Add retry to the fetcher"),
                ("assistant", "Checking the fetcher"),
                ("assistant", "Added retry with backoff"),
                ("user", "Cap retries at three"),
            ],
        )

    def test_extracts_spawn_agent_and_delegate_task_briefs(self) -> None:
        self.rollout(
            self.SESSION_ID,
            {},
            codex_message("user", ["Review the fetcher"], ["user.text"]),
            self.function_call("spawn_agent", task_name="close_review", message="Review retry handling"),
            self.function_call(
                "spawn_agent", task_name="sealed", message="gAAAAABrH5rv0UgYnEMarPV_76epKxQq-FcgbZoWpGU="
            ),
            self.function_call("mcp__t3-code__delegate_task", title="Fix", role="implementation", task="Cap retries"),
        )

        self.assertEqual(
            self.sliced_texts(self.SESSION_ID),
            [
                ("user", "Review the fetcher"),
                ("delegation", "Review retry handling"),
                ("delegation", "(brief is encrypted in the Codex rollout and cannot be read locally)"),
                ("delegation", "Cap retries"),
            ],
        )
        self.assertEqual(
            self.sliced_meta(self.SESSION_ID),
            [
                {"tool": "spawn_agent", "title": "close_review"},
                {"tool": "spawn_agent", "title": "sealed"},
                {"tool": "mcp__t3-code__delegate_task", "title": "Fix", "role": "implementation"},
            ],
        )

    def test_reads_plain_archived_rollout_with_cwd_from_turn_context(self) -> None:
        archived = "01a00000-0000-7000-8000-000000000004"
        self.write_jsonl(
            self.home / ".codex" / "archived_sessions" / f"rollout-2026-01-02T03-00-00-{archived}.jsonl",
            [
                {"type": "session_meta", "payload": {"id": archived}},
                {"type": "turn_context", "payload": {"cwd": str(self.repo / "pkg")}},
                codex_message("user", ["Archive me"], ["user.text"]),
            ],
        )

        rows = self.cli_json("list", "--repo", self.repo)

        self.assertEqual([(row["id"], row["workspaces"]) for row in rows], [(archived, [str(self.repo / "pkg")])])

    def test_falls_back_to_zstd_command_without_stdlib_module(self) -> None:
        path = self.rollout(self.SESSION_ID, {}, codex_message("user", ["Fallback works"], ["user.text"]))
        bin_dir = self.home / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "zstd"
        fake.write_text(
            "#!/bin/sh\n"
            f'exec "{sys.executable}" -c \'import sys, compression.zstd as z; '
            'sys.stdout.buffer.write(z.decompress(open(sys.argv[1], "rb").read()))\' "$2"\n',
            encoding="utf-8",
        )
        fake.chmod(0o755)

        with mock.patch.object(slicer, "zstd", None), mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
            transcript = slicer.load_codex(path)

        self.assertEqual([item.text for item in transcript.items], ["Fallback works"])


class AntigravitySourceTest(SliceSessionTestCase):
    T3_PROMPT = (
        "<USER_REQUEST>\n<t3_code_instructions>\n## T3 Code interaction mode\n</t3_code_instructions>\n\n"
        "<user_request>\nShip the importer\n</user_request><runtime_info>running in T3 Code</runtime_info>\n"
        "</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2026-01-02.\n</ADDITIONAL_METADATA>\n"
        "<USER_SETTINGS_CHANGE>\nThe user changed setting `Model Selection`.\n</USER_SETTINGS_CHANGE>"
    )
    QUOTE_PROMPT = (
        "<USER_REQUEST>\n[assistant-quote-1]\n\n<assistant_citations>\n"
        "The following citations refer to earlier assistant responses.\n"
        + json.dumps(
            [{"id": "assistant-quote-1", "citation": {"text": "Importer\nshipped", "comment": "Add a dry-run flag"}}],
            indent=2,
        )
        + "\n</assistant_citations>\n</USER_REQUEST>\n"
        "<ADDITIONAL_METADATA>\nThe current local time is: 2026-01-02.\n</ADDITIONAL_METADATA>"
    )

    def conversation(
        self,
        root: Path,
        conversation_id: str,
        steps: list[dict[str, object]],
        *,
        parent: str = "",
        truncated_steps: list[dict[str, object]] | None = None,
    ) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(root / "conversation_summaries.db") as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, workspace_uris TEXT, parent_conversation_id TEXT)"
            )
            connection.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?)",
                (conversation_id, f"Title of {conversation_id}", json.dumps([self.repo.as_uri()]), parent),
            )
        connection.close()
        logs = root / "brain" / conversation_id / ".system_generated" / "logs"
        truncated = [
            {
                **step,
                "content": "<USER_REQUEST>\n<t3_code_instructions>\n<truncated 99 bytes>\n",
                "truncated_fields": ["content"],
            }
            if step["type"] == "USER_INPUT"
            else step
            for step in (truncated_steps or steps)
        ]
        self.write_jsonl(logs / "transcript.jsonl", truncated)
        self.write_jsonl(logs / "transcript_full.jsonl", steps)
        return logs

    def test_strips_wrappers_and_keeps_user_request_and_citation_comment(self) -> None:
        root = self.home / ".gemini" / "antigravity-cli"
        self.conversation(
            root,
            "a9000000-0000-4000-8000-000000000001",
            [
                antigravity_step(0, "USER_INPUT", source="USER_EXPLICIT", content=self.T3_PROMPT),
                antigravity_step(1, "PLANNER_RESPONSE", source="MODEL", tool_calls=[{"name": "run_command"}]),
                antigravity_step(2, "GENERIC", source="MODEL", content="tool output dump"),
                antigravity_step(
                    3, "SYSTEM_MESSAGE", source="SYSTEM", content="<SYSTEM_MESSAGE>\ntask finished\n</SYSTEM_MESSAGE>"
                ),
                antigravity_step(4, "PLANNER_RESPONSE", source="MODEL", content="Importer shipped", thinking="hidden"),
                antigravity_step(5, "USER_INPUT", source="USER_EXPLICIT", content=self.QUOTE_PROMPT),
            ],
        )
        self.conversation(
            root,
            "a9000000-0000-4000-8000-000000000002",
            [
                antigravity_step(
                    0, "USER_INPUT", source="USER_EXPLICIT", content="<USER_REQUEST>\nchild brief\n</USER_REQUEST>"
                )
            ],
            parent="a9000000-0000-4000-8000-000000000001",
        )

        rows = self.cli_json("list", "--repo", self.repo)

        self.assertEqual(
            [(row["id"], row["title"]) for row in rows],
            [("a9000000-0000-4000-8000-000000000001", "Title of a9000000-0000-4000-8000-000000000001")],
        )
        self.assertEqual(
            self.sliced_texts("a9000000-0000-4000-8000-000000000001"),
            [
                ("user", "Ship the importer"),
                ("assistant", "Importer shipped"),
                ("user", "[assistant-quote-1]\n\n> [assistant-quote-1] Importer shipped\nAdd a dry-run flag"),
            ],
        )

    def test_extracts_subagent_briefs_from_plain_and_json_encoded_arguments(self) -> None:
        prompt = antigravity_step(
            0, "USER_INPUT", source="USER_EXPLICIT", content="<USER_REQUEST>\nAudit memory\n</USER_REQUEST>"
        )
        invoke = {"Prompt": 'Audit the "memory" files', "Role": "Memory Auditor", "TypeName": "self"}
        delegate = {
            "title": "Apply the audit",
            "role": "implementation",
            "target": {"model": "claude-test", "providerInstanceId": "claudeAgent"},
            "task": "Delete stale memory files",
        }

        def planner(encode) -> dict[str, object]:
            calls = [
                {"name": "invoke_subagent", "args": {key: encode(value) for key, value in invoke.items()}},
                {"name": "mcp_t3-code_delegate_task", "args": {key: encode(value) for key, value in delegate.items()}},
                {"name": "manage_subagents", "args": {"Action": encode("list")}},
            ]
            return antigravity_step(1, "PLANNER_RESPONSE", source="MODEL", tool_calls=calls)

        conversation_id = "a9000000-0000-4000-8000-000000000003"
        logs = self.conversation(
            self.home / ".gemini" / "antigravity-cli",
            conversation_id,
            [prompt, planner(lambda value: value)],
            truncated_steps=[prompt, planner(json.dumps)],
        )
        expected_meta = [
            {"tool": "invoke_subagent", "role": "Memory Auditor", "agent": "self"},
            {
                "tool": "mcp_t3-code_delegate_task",
                "title": "Apply the audit",
                "role": "implementation",
                "model": "claude-test",
                "provider": "claudeAgent",
            },
        ]

        for transcript in (logs / "transcript_full.jsonl", logs / "transcript.jsonl"):
            items = slicer.load_antigravity(transcript, "").items
            delegations = [item for item in items if item.role == "delegation"]
            self.assertEqual(
                [item.text for item in delegations], ['Audit the "memory" files', "Delete stale memory files"]
            )
            self.assertEqual([dict(item.meta) for item in delegations], expected_meta)

    def test_hides_t3_hosted_conversations_when_t3_lists_threads(self) -> None:
        native = "a9000000-0000-4000-8000-0000000000b1"
        hosted = "a9000000-0000-4000-8000-0000000000b2"
        prompt = [
            antigravity_step(0, "USER_INPUT", source="USER_EXPLICIT", content="<USER_REQUEST>\nhello\n</USER_REQUEST>")
        ]
        self.conversation(self.home / ".gemini" / "antigravity-cli", native, prompt)
        hosted_root = self.home / ".t3" / "userdata" / "providers" / "antigravity" / "instance" / "antigravity-acp"
        self.conversation(hosted_root, hosted, prompt)
        connection = self.t3_database()
        self.t3_thread(connection, "thread-root-0001", messages=(("user", "hi", {"createdBy": "user"}),))

        self.assertEqual(self.listed_ids(), ["thread-root-0001", native])
        self.assertEqual(self.listed_ids("--source", "antigravity"), [hosted, native])
        self.assertEqual(self.sliced_texts(hosted), [("user", "hello")])


class PiSourceTest(SliceSessionTestCase):
    def test_reads_user_and_assistant_text_blocks_and_subagent_briefs(self) -> None:
        def message(role: str, content: object, **extra: object) -> dict[str, object]:
            return {"type": "message", "timestamp": stamp(1), "message": {"role": role, "content": content, **extra}}

        def tool_call(name: str, **arguments: object) -> dict[str, object]:
            return {"type": "toolCall", "id": f"call-{name}", "name": name, "arguments": arguments}

        self.write_jsonl(
            self.home / ".pi" / "agent" / "sessions" / "--demo--" / "2026-01-02T03-00-00-000Z_p1000000-0001.jsonl",
            [
                {"type": "session", "id": "p1000000-0001", "cwd": str(self.repo), "timestamp": stamp(0)},
                {"type": "model_change", "provider": "test"},
                message("system", "You are pi"),
                message("user", [text_block("Tidy the build script")]),
                {"type": "session_info", "name": "Build script tidy"},
                message(
                    "assistant",
                    [
                        {"type": "thinking", "thinking": "hidden reasoning"},
                        text_block("Reading the script"),
                        tool_call("read", path="build.sh"),
                        tool_call("spawn_subagent", description="Docs audit", prompt="Audit the build docs"),
                        tool_call("subagent", prompt="Check the Makefile"),
                        tool_call("mcp_t3-code_delegate_task", title="Fix", task="Tidy build.sh"),
                    ],
                ),
                message("toolResult", [text_block("tool output")], toolName="read"),
                message("bashExecution", None, command="ls", output="files"),
                message("assistant", [text_block("Build script tidied")]),
            ],
        )

        rows = self.cli_json("list", "--repo", self.repo)

        self.assertEqual(
            [(row["source"], row["id"], row["title"]) for row in rows], [("pi", "p1000000-0001", "Build script tidy")]
        )
        self.assertEqual(
            self.sliced_texts("p1000000-0001"),
            [
                ("user", "Tidy the build script"),
                ("assistant", "Reading the script"),
                ("delegation", "Audit the build docs"),
                ("delegation", "Check the Makefile"),
                ("delegation", "Tidy build.sh"),
                ("assistant", "Build script tidied"),
            ],
        )
        self.assertEqual(
            self.sliced_meta("p1000000-0001"),
            [
                {"tool": "spawn_subagent", "title": "Docs audit"},
                {"tool": "subagent"},
                {"tool": "mcp_t3-code_delegate_task", "title": "Fix"},
            ],
        )


class SliceViewTest(unittest.TestCase):
    def session(self, *entries: tuple[str, str], kind: str = "root"):
        items = tuple(
            slicer.Item(role, text, stamp(index % 60), (("title", "Worker"), ("child", "thread-child")))
            if role == "delegation"
            else slicer.Item(role, text, stamp(index % 60))
            for index, (role, text) in enumerate(entries)
        )
        return slicer.Session(
            source="claude",
            session_id="session-0001",
            title="Fixture",
            session_kind=kind,
            t3_thread="",
            workspaces=("/repo", "/repo-worktrees/feature"),
            updated=datetime(2026, 1, 2, tzinfo=UTC),
            items=items,
        )

    def view(self, session, *, head: int = 4, tail: int = 6, context_chars: int = 500, max_chars: int = 3000):
        return slicer.build_slice(session, head, tail, context_chars, max_chars)

    def indexes(self, view: dict[str, object], key: str) -> list[int]:
        return [entry["index"] for entry in view[key]]

    def test_short_session_never_repeats_an_item(self) -> None:
        view = self.view(self.session(("user", "u1"), ("assistant", "a1"), ("user", "u2")))

        self.assertEqual(self.indexes(view, "initial_window"), [1, 2, 3])
        self.assertEqual(self.indexes(view, "human_trajectory"), [])
        self.assertEqual(self.indexes(view, "recent_window"), [])

    def test_recent_window_takes_only_items_after_the_initial_window(self) -> None:
        session = self.session(*[(role, f"{role}{turn}") for turn in range(3) for role in ("user", "assistant")])

        view = self.view(session)

        self.assertEqual(self.indexes(view, "initial_window"), [1, 2, 3, 4])
        self.assertEqual(self.indexes(view, "human_trajectory"), [])
        self.assertEqual(self.indexes(view, "recent_window"), [5, 6])

    def test_middle_keeps_every_user_item_with_the_preceding_assistant_run(self) -> None:
        session = self.session(
            *[
                entry
                for turn in range(30)
                for entry in (("user", f"u{turn}"), ("assistant", f"draft{turn}"), ("assistant", f"answer{turn}" * 3))
            ]
        )

        view = self.view(session, head=2, tail=2, context_chars=4)
        middle = view["human_trajectory"]

        users = [entry for entry in middle if entry["role"] == "user"]
        self.assertEqual([entry["text"] for entry in users], [f"u{turn}" for turn in range(1, 30)])
        self.assertEqual([entry["index"] for entry in users], list(range(4, 90, 3)))
        self.assertEqual(
            middle[0] | {"timestamp": ""},
            {
                "index": 3,
                "role": "assistant",
                "timestamp": "",
                "chars": 21,
                "clipped": True,
                "meta": {},
                "text": "…wer0",
                "assistant_run": {"first": 3, "last": 3, "messages": 1},
            },
        )
        self.assertEqual(middle[2]["assistant_run"], {"first": 5, "last": 6, "messages": 2})
        self.assertEqual((middle[2]["index"], middle[2]["text"]), (6, "…wer1"))
        self.assertEqual(self.indexes(view, "recent_window"), [89, 90])
        self.assertEqual(
            {key: view["session"][key] for key in ("user_messages", "assistant_messages", "delegations", "items")},
            {"user_messages": 30, "assistant_messages": 60, "delegations": 0, "items": 90},
        )

    def test_middle_keeps_short_assistant_messages_whole_and_marks_runs_between_events(self) -> None:
        session = self.session(
            ("user", "u0"),
            ("assistant", "Pick 1 or 2"),
            ("user", "1でOK"),
            ("assistant", "Delegating"),
            ("delegation", "Implement option 1 " + "x" * 40),
            ("assistant", "Worker done"),
            ("assistant", "All verified"),
            ("user", "u-last"),
        )

        view = self.view(session, head=1, tail=1, context_chars=20)
        middle = view["human_trajectory"]

        self.assertEqual(
            [(entry["index"], entry["role"], entry["text"], entry["clipped"]) for entry in middle],
            [
                (2, "assistant", "Pick 1 or 2", False),
                (3, "user", "1でOK", False),
                (4, "assistant", "Delegating", False),
                (5, "delegation", "Implement option 1 …", True),
                (7, "assistant", "All verified", False),
            ],
        )
        self.assertEqual(middle[4]["assistant_run"], {"first": 6, "last": 7, "messages": 2})
        self.assertEqual(middle[3]["meta"], {"title": "Worker", "child": "thread-child"})

    def test_zero_context_chars_drops_assistant_tails_and_delegation_previews(self) -> None:
        session = self.session(("user", "u0"), ("assistant", "a0"), ("delegation", "brief"), ("user", "u1"))

        middle = self.view(session, head=1, tail=0, context_chars=0)["human_trajectory"]

        self.assertEqual(
            [(entry["index"], entry["role"], entry["text"]) for entry in middle],
            [(2, "assistant", ""), (3, "delegation", ""), (4, "user", "u1")],
        )

    def test_clips_long_items_to_head_and_tail_unless_limit_is_zero(self) -> None:
        text = "H" * 30 + "m" * 40 + "T" * 30
        session = self.session(("user", text), ("assistant", text))

        clipped = self.view(session, max_chars=10)["initial_window"]
        full = self.view(session, max_chars=0)["initial_window"]

        self.assertEqual(clipped[0]["text"], "HHHH\n…[+90 chars omitted; use around #1]…\nTTTTTT")
        self.assertEqual(clipped[1]["text"], "HHHH\n…[+90 chars omitted; use around #2]…\nTTTTTT")
        self.assertEqual([entry["clipped"] for entry in clipped], [True, True])
        self.assertEqual([(entry["text"], entry["clipped"]) for entry in full], [(text, False), (text, False)])
        self.assertEqual(slicer.clip_middle("short", 10, 1), "short")

    def test_around_shows_unclipped_items_with_the_same_indexes_as_slice(self) -> None:
        brief = "Implement the cache " + "x" * 5000
        session = self.session(
            ("user", "u0"),
            ("assistant", "first reply"),
            ("delegation", brief),
            ("assistant", "second reply"),
            ("assistant", "third reply"),
            ("user", "u1"),
            ("assistant", "a-last"),
        )

        slice_view = self.view(session, head=1, tail=1)
        around = slicer.build_around(session, 3, before=1, after=2, max_chars=0)

        self.assertEqual(
            [(entry["index"], entry["role"], entry["text"], entry["target"]) for entry in around["items"]],
            [
                (2, "assistant", "first reply", False),
                (3, "delegation", brief, True),
                (4, "assistant", "second reply", False),
                (5, "assistant", "third reply", False),
            ],
        )
        self.assertEqual(around["target"], 3)
        sliced = {entry["index"]: entry for entry in slice_view["human_trajectory"]}
        self.assertEqual((sliced[3]["chars"], sliced[3]["clipped"]), (len(brief), True))
        self.assertEqual(sliced[5]["assistant_run"], {"first": 4, "last": 5, "messages": 2})
        self.assertEqual(sliced[6]["text"], "u1")

    def test_around_clamps_the_window_and_rejects_unknown_indexes(self) -> None:
        session = self.session(("user", "u0"), ("assistant", "a" * 50), ("user", "u1"))

        first = slicer.build_around(session, 1, before=2, after=1, max_chars=10)
        last = slicer.build_around(session, 3, before=1, after=5, max_chars=0)

        self.assertEqual([entry["index"] for entry in first["items"]], [1, 2])
        self.assertEqual(first["items"][1]["text"], "aaaa\n…[+40 chars omitted; use around #2]…\naaaaaa")
        self.assertEqual([entry["index"] for entry in last["items"]], [2, 3])
        for index in (0, 4):
            with self.assertRaisesRegex(slicer.SliceError, r"outside #1\.\.#3"):
                slicer.build_around(session, index, before=1, after=1, max_chars=0)

    def test_markdown_has_header_sections_and_compact_headings(self) -> None:
        session = self.session(
            ("user", "u0"),
            ("assistant", "a0"),
            ("user", "u1"),
            ("assistant", "draft"),
            ("assistant", "A" * 30),
            ("delegation", "B" * 30),
            ("user", "u2"),
            ("assistant", "a2"),
        )

        markdown = slicer.render_slice(self.view(session, head=2, tail=2, context_chars=10))

        self.assertIn(
            "# Session Slice: Fixture\n\n- Source: claude\n- ID: session-0001\n- Kind: root\n"
            "- Workspaces: /repo, /repo-worktrees/feature\n",
            markdown,
        )
        self.assertIn("- Items: 3 user, 4 assistant, 1 delegation (#1..#8)", markdown)
        expected = (
            "## Initial Window",
            "### [#1] user · 2026-01-02 03:00Z\n\nu0",
            "## Human Trajectory",
            "### [#3] user · 2026-01-02 03:02Z\n\nu1",
            "### [#4..#5] 2 assistant messages · 2026-01-02 03:04Z (#5 tail, 30 chars)\n\n…AAAAAAAAAA",
            "### [#6] delegation · 2026-01-02 03:05Z (title=Worker, 30 chars; full brief: around #6)\n\nBBBBBBBBB…",
            "## Recent Window",
            "### [#7] user · 2026-01-02 03:06Z\n\nu2",
            "### [#8] assistant · 2026-01-02 03:07Z\n\na2",
        )
        self.assertEqual(sorted(expected, key=markdown.index), list(expected))

    def test_around_markdown_marks_the_target_and_lists_all_delegation_meta(self) -> None:
        session = self.session(("user", "u0"), ("delegation", "Full brief"), ("assistant", "a0"), kind="child")

        markdown = slicer.render_around(slicer.build_around(session, 2, before=1, after=1, max_chars=0))

        self.assertIn("# Session Around #2: Fixture", markdown)
        self.assertIn("- Kind: child (delegated/subagent) — user items are orchestrator briefs", markdown)
        self.assertIn(
            "### [#2] delegation · 2026-01-02 03:01Z (title=Worker, child=thread-child, 10 chars) ← target"
            "\n\nFull brief\n",
            markdown,
        )
        self.assertIn("### [#3] assistant · 2026-01-02 03:02Z\n\na0", markdown)


class RepoMatchingTest(SliceSessionTestCase):
    def linked_worktree(self, path: Path, name: str) -> Path:
        git_dir = self.repo / ".git" / "worktrees" / name
        git_dir.mkdir(parents=True)
        (git_dir / "commondir").write_text("../..\n", encoding="utf-8")
        path.mkdir(parents=True)
        (path / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
        return path

    def test_path_matches_subdirectories_and_worktree_layouts(self) -> None:
        linked = self.linked_worktree(self.home / "elsewhere" / "wt", "wt")
        matcher = slicer.RepoMatcher.parse(str(self.repo))

        self.assertFalse(matcher.worktree_only)
        for workspace in (
            self.repo,
            self.repo / "packages" / "core",
            self.repo.with_name("demo-worktrees") / "feature" / "x",
            self.home / ".t3" / "worktrees" / "demo" / "t3-1234",
            linked,
            linked / "sub",
        ):
            self.assertTrue(matcher.matches(str(workspace)), workspace)
        for workspace in (self.repo.with_name("demo2"), self.home / "src" / "other", self.home / "notes" / "demo"):
            self.assertFalse(matcher.matches(str(workspace)), workspace)
        self.assertFalse(matcher.matches(""))

    def test_subdirectory_of_the_main_checkout_matches_the_whole_repository(self) -> None:
        (self.repo / "packages").mkdir()

        matcher = slicer.RepoMatcher.parse(str(self.repo / "packages"))

        self.assertEqual((matcher.name, matcher.worktree_only), ("demo", False))
        self.assertTrue(matcher.matches(str(self.repo / "docs")))

    def test_linked_worktree_path_matches_only_that_worktree(self) -> None:
        linked = self.linked_worktree(self.home / ".t3" / "worktrees" / "demo" / "t3-1", "t3-1")
        sibling = self.linked_worktree(self.home / ".t3" / "worktrees" / "demo" / "t3-2", "t3-2")
        (linked / "packages").mkdir()

        for value in (linked, linked / "packages"):
            matcher = slicer.RepoMatcher.parse(str(value))

            self.assertTrue(matcher.worktree_only)
            self.assertTrue(matcher.matches(str(linked)))
            self.assertTrue(matcher.matches(str(linked / "packages" / "core")))
            for workspace in (self.repo, self.repo / "packages", sibling):
                self.assertFalse(matcher.matches(str(workspace)), workspace)

    def test_name_matches_path_components_only(self) -> None:
        matcher = slicer.RepoMatcher.parse("demo-missing-repo")

        self.assertTrue(matcher.matches("/work/demo-missing-repo/pkg"))
        self.assertTrue(matcher.matches("/work/demo-missing-repo-worktrees/feature"))
        self.assertFalse(matcher.matches("/work/demo-missing-repo-2"))

    def test_linked_worktree_selects_its_child_session_instead_of_the_main_root(self) -> None:
        linked = self.linked_worktree(self.home / ".t3" / "worktrees" / "demo" / "t3-1", "t3-1")
        root = "c1a0de00-0000-4000-8000-0000000000e1"
        worker = "c1a0de00-0000-4000-8000-0000000000e2"
        self.claude_session(root, [claude_user("human request")])
        self.claude_session(worker, [claude_user("orchestrator brief")], cwd=linked / "packages", entrypoint="sdk-py")

        self.assertEqual(self.listed_ids("--repo", self.repo), [root])
        self.assertEqual(self.listed_ids("--repo", self.repo, "--include-children"), [worker, root])
        self.assertEqual(
            [(row["id"], row["session_kind"]) for row in self.cli_json("list", "--repo", linked)], [(worker, "child")]
        )
        self.assertEqual(self.sliced_texts("--repo", linked), [("user", "orchestrator brief")])
        self.assertEqual(self.sliced_texts("--repo", self.repo, "--include-children"), [("user", "human request")])
        around = self.cli_json("around", 1, "--repo", linked)
        self.assertEqual((around["session"]["id"], around["session"]["session_kind"]), (worker, "child"))

    def test_linked_worktree_prefers_a_root_session_that_ran_in_it(self) -> None:
        linked = self.linked_worktree(self.home / ".t3" / "worktrees" / "demo" / "t3-1", "t3-1")
        typed = "c1a0de00-0000-4000-8000-0000000000f1"
        worker = "c1a0de00-0000-4000-8000-0000000000f2"
        self.claude_session(typed, [claude_user("typed in the worktree")], cwd=linked)
        self.claude_session(worker, [claude_user("orchestrator brief")], cwd=linked, entrypoint="sdk-py")

        self.assertEqual(self.listed_ids("--repo", linked), [worker, typed])
        self.assertEqual(self.sliced_texts("--repo", linked), [("user", "typed in the worktree")])

    def test_slice_picks_newest_matching_session_and_honors_exclude_id(self) -> None:
        older = "c1a0de00-0000-4000-8000-0000000000c1"
        newer = "c1a0de00-0000-4000-8000-0000000000c2"
        unrelated = "c1a0de00-0000-4000-8000-0000000000c3"
        self.claude_session(older, [claude_user("older prompt")])
        self.claude_session(newer, [claude_user("newer prompt")], cwd=self.repo.with_name("demo-worktrees") / "feature")
        self.claude_session(unrelated, [claude_user("unrelated prompt")], cwd=self.home / "src" / "other")

        self.assertEqual(self.listed_ids("--repo", self.repo), [newer, older])
        self.assertEqual(self.listed_ids("--repo", self.repo, "--limit", 1), [newer])
        self.assertEqual(self.sliced_texts("--repo", self.repo), [("user", "newer prompt")])
        self.assertEqual(self.sliced_texts("--repo", self.repo, "--exclude-id", newer), [("user", "older prompt")])
        self.assertEqual(
            self.sliced_texts(self.home / ".claude" / "projects" / "-demo" / f"{older}.jsonl"),
            [("user", "older prompt")],
        )

    def test_around_accepts_a_target_or_a_repo(self) -> None:
        session_id = "c1a0de00-0000-4000-8000-0000000000d0"
        self.claude_session(
            session_id,
            [claude_user("question"), claude_assistant(text_block("first")), claude_assistant(text_block("second"))],
        )

        by_target = self.cli_json("around", "c1a0de00", 2, "--before", 0, "--after", 0)
        by_repo = self.cli_json("around", "#3", "--repo", self.repo)

        self.assertEqual([(entry["index"], entry["text"]) for entry in by_target["items"]], [(2, "first")])
        self.assertEqual(
            [(entry["index"], entry["text"], entry["target"]) for entry in by_repo["items"]],
            [(1, "question", False), (2, "first", False), (3, "second", True)],
        )
        self.assertIn("### [#3] assistant · 2026-01-02 03:02Z ← target", self.run_cli("around", "c1a0de00", 3).stdout)

        errors = {
            "needs a target ID or path, or --repo": self.run_cli("around", 2),
            "index must be a positive integer": self.run_cli("around", "c1a0de00", "two"),
            "takes <target> <index>": self.run_cli("around", "c1a0de00", 1, 2),
            "outside #1..#3": self.run_cli("around", "c1a0de00", 9),
        }
        for message, result in errors.items():
            self.assertEqual(result.returncode, 1, message)
            self.assertIn(message, result.stderr)

    def test_reports_missing_and_ambiguous_targets(self) -> None:
        self.claude_session("c1a0de00-0000-4000-8000-0000000000d1", [claude_user("one")])
        self.claude_session("c1a0de00-0000-4000-8000-0000000000d2", [claude_user("two")])

        missing = self.run_cli("slice", "no-such-session")
        ambiguous = self.run_cli("slice", "c1a0de00")
        unspecified = self.run_cli("slice")
        unmatched = self.run_cli("slice", "--repo", self.home / "src" / "other-repo")

        self.assertEqual(
            (missing.returncode, ambiguous.returncode, unspecified.returncode, unmatched.returncode), (1, 1, 1, 1)
        )
        self.assertIn("no session matches 'no-such-session'", missing.stderr)
        self.assertIn("is ambiguous", ambiguous.stderr)
        self.assertIn("slice needs a target ID or path, or --repo", unspecified.stderr)
        self.assertIn("no session matches --repo", unmatched.stderr)


if __name__ == "__main__":
    unittest.main()
