#!/usr/bin/env python3
from __future__ import annotations

import argparse
import functools
import json
import re
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import chain, islice, pairwise
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

try:
    from compression import zstd
except ImportError:
    zstd = None


MIN_ID_PREFIX = 8
PROBE_RECORD_LIMIT = 200
TITLE_LENGTH = 80
ROLES = ("user", "assistant")
UNREADABLE = (OSError, ValueError, EOFError, sqlite3.Error) + ((zstd.ZstdError,) if zstd else ())

WRAPPER_BLOCK = re.compile(
    r"<(system-reminder|t3_code_instructions|runtime_info|ADDITIONAL_METADATA|SYSTEM_MESSAGE|USER_SETTINGS_CHANGE)>"
    r".*?</\1>",
    re.DOTALL,
)
CITATIONS_BLOCK = re.compile(r"<assistant_citations>(.*?)</assistant_citations>", re.DOTALL)
CITATION_LINK = re.compile(r"\[[^\]]*\]\((t3-citation://[^)\s]+)\)")
SYNTHETIC_PREFIXES = (
    "<command-",
    "<task-notification>",
    "<local-command",
    "<bash-input>",
    "<bash-stdout>",
    "<ci-monitor-event>",
    "[Request interrupted",
    "This session is being continued from a previous conversation",
    "# AGENTS.md instructions",
    "<environment_context>",
    "<subagent_notification>",
    "<codex_internal_context",
    "<goal_context>",
    "<skill>",
    "<turn_aborted>",
    "<recommended_plugins>",
    "<user_action>",
    "<external_codex_apps_open_page>",
    "<image>",
)
# Claude Code interleaves multi-megabyte telemetry lines; matching the compact
# serialized type before json.loads keeps large transcripts readable in seconds.
CLAUDE_RECORD = re.compile(r'"type":\s?"(?:user|assistant|custom-title|agent-name|ai-title)"')
CLAUDE_TITLE_FIELDS = {"custom-title": "customTitle", "agent-name": "agentName", "ai-title": "aiTitle"}
CODEX_SESSION_ID = re.compile(r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.jsonl")
# Codex stores spawn_agent briefs as opaque ciphertext in the rollout; no local key decrypts them.
CODEX_CIPHERTEXT = re.compile(r"gAAAAA[\w-]+=*")
DELEGATION_TOOLS = frozenset({"Agent", "Task", "spawn_agent", "invoke_subagent", "subagent", "spawn_subagent"})
DELEGATION_PROMPT_KEYS = ("prompt", "task", "message")
DELEGATION_SUMMARY_META = frozenset({"title", "role", "agent", "driver", "model"})
DELEGATION_META_KEYS = (
    ("title", ("title", "description", "task_name")),
    ("role", ("role",)),
    ("agent", ("subagent_type", "agent_type", "typename")),
    ("model", ("model",)),
    ("provider", ("provider",)),
)


class SliceError(Exception):
    pass


@dataclass(frozen=True)
class Item:
    role: str
    text: str
    timestamp: str
    meta: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Transcript:
    title: str
    items: tuple[Item, ...]


@dataclass(frozen=True)
class Probe:
    workspaces: tuple[str, ...] = ()
    root_session: bool = True
    hosted_by_t3: bool = False
    t3_thread: str = ""


@dataclass(frozen=True)
class T3Host:
    thread_id: str
    child: bool


@dataclass(frozen=True)
class Candidate:
    source: str
    session_id: str
    updated: datetime
    probe: Callable[[], Probe]
    load: Callable[[], Transcript]


@dataclass(frozen=True)
class Session:
    source: str
    session_id: str
    title: str
    session_kind: str
    t3_thread: str
    workspaces: tuple[str, ...]
    updated: datetime
    items: tuple[Item, ...]

    def count(self, role: str) -> int:
        return sum(item.role == role for item in self.items)

    def summary(self) -> dict[str, object]:
        return {
            "source": self.source,
            "id": self.session_id,
            "title": self.title,
            "session_kind": self.session_kind,
            "t3_thread": self.t3_thread,
            "workspaces": list(self.workspaces),
            "started": format_time(self.items[0].timestamp) if self.items else "",
            "updated": format_time(self.updated),
            "user_messages": self.count("user"),
            "assistant_messages": self.count("assistant"),
            "delegations": self.count("delegation"),
            "items": len(self.items),
        }


def parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def format_time(value: datetime | str) -> str:
    parsed = parse_time(value) if isinstance(value, str) else value
    if parsed is None:
        return str(value)
    return parsed.astimezone(UTC).strftime("%Y-%m-%d %H:%MZ")


def modified_time(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def open_lines(path: Path) -> Iterator[str]:
    if path.suffix != ".zst":
        with path.open(encoding="utf-8", errors="replace") as handle:
            yield from handle
        return
    if zstd is not None:
        with zstd.open(path, "rt", encoding="utf-8", errors="replace") as handle:
            yield from handle
        return
    with subprocess.Popen(
        ["zstd", "-dc", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as process:
        assert process.stdout is not None
        yield from process.stdout
    if process.returncode:
        raise OSError(f"zstd -dc exited with {process.returncode}: {path}")


def read_records(path: Path, line_filter: re.Pattern[str] | None = None) -> Iterator[dict[str, object]]:
    for line in open_lines(path):
        if line_filter is not None and not line_filter.search(line):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            yield record


def connect_readonly(path: Path) -> sqlite3.Connection:
    uri = path.resolve().as_uri()
    connection = sqlite3.connect(f"{uri}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA schema_version").fetchone()
    except sqlite3.OperationalError:
        connection.close()
        connection = sqlite3.connect(f"{uri}?mode=ro&immutable=1", uri=True)
    return connection


def text_blocks(content: object, kinds: tuple[str, ...]) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        block["text"]
        for block in content
        if isinstance(block, dict) and block.get("type") in kinds and isinstance(block.get("text"), str)
    )


def unwrap(text: str, tag: str) -> str:
    match = re.search(rf"<{tag}>(.*)</{tag}>", text, re.DOTALL)
    return match.group(1) if match else text


def quoted_comment(quote: str, comment: object) -> str:
    lines = [f"> {' '.join(quote.split())}"]
    if comment:
        lines.append(str(comment))
    return "\n".join(lines)


def render_citations(text: str) -> str:
    def render_block(match: re.Match[str]) -> str:
        body = match.group(1)
        start = body.find("\n[")
        try:
            entries = json.loads(body[start:]) if start >= 0 else None
        except json.JSONDecodeError:
            entries = None
        if not isinstance(entries, list):
            return match.group(0)
        citations = [
            (entry.get("id", ""), entry["citation"])
            for entry in entries
            if isinstance(entry, dict) and isinstance(entry.get("citation"), dict)
        ]
        return "\n".join(
            quoted_comment(f"[{label}] {citation.get('text', '')}", citation.get("comment"))
            for label, citation in citations
        )

    def render_link(match: re.Match[str]) -> str:
        query = parse_qs(urlparse(match.group(1)).query)
        return f"\n{quoted_comment(query.get('text', [''])[0], query.get('comment', [''])[0])}\n"

    return CITATION_LINK.sub(render_link, CITATIONS_BLOCK.sub(render_block, text))


def human_text(raw: str) -> str | None:
    text = render_citations(WRAPPER_BLOCK.sub("", raw)).strip()
    if not text or text.startswith(SYNTHETIC_PREFIXES):
        return None
    return text


def collect(
    items: list[Item], role: str, text: str | None, timestamp: object, meta: tuple[tuple[str, str], ...] = ()
) -> None:
    if text and text.strip():
        items.append(Item(role, text.strip(), timestamp if isinstance(timestamp, str) else "", meta))


def decoded(value: object) -> object:
    if not isinstance(value, str):
        return value
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return value
    return parsed if isinstance(parsed, (str, dict)) else value


def collect_delegation(items: list[Item], name: object, arguments: object, timestamp: object) -> None:
    if not isinstance(name, str) or (name not in DELEGATION_TOOLS and not name.endswith("delegate_task")):
        return
    arguments = decoded(arguments)
    if not isinstance(arguments, dict):
        return
    # Antigravity's truncated transcript JSON-encodes every argument value a second time.
    fields = {key.lower(): decoded(value) for key, value in arguments.items() if isinstance(key, str)}
    target = fields.get("target")
    if isinstance(target, dict):
        fields = {"model": target.get("model"), "provider": target.get("providerInstanceId")} | fields
    found = (
        (label, next((fields[key] for key in keys if fields.get(key)), None)) for label, keys in DELEGATION_META_KEYS
    )
    meta = (("tool", name), *((label, value) for label, value in found if isinstance(value, str)))
    prompt = next((fields[key] for key in DELEGATION_PROMPT_KEYS if isinstance(fields.get(key), str)), None)
    if prompt and CODEX_CIPHERTEXT.fullmatch(prompt):
        prompt = "(brief is encrypted in the Codex rollout and cannot be read locally)"
    collect(items, "delegation", prompt, timestamp, meta)


def collect_tool_delegations(
    items: list[Item], content: object, block_type: str, arguments_key: str, timestamp: object
) -> None:
    for block in content if isinstance(content, list) else ():
        if isinstance(block, dict) and block.get("type") == block_type:
            collect_delegation(items, block.get("name"), block.get(arguments_key), timestamp)


def summarize(text: str, length: int = TITLE_LENGTH) -> str:
    line = " ".join(text.split())
    return line if len(line) <= length else line[: length - 1] + "…"


def constant(probe: Probe) -> Callable[[], Probe]:
    return lambda: probe


def t3_database(home: Path) -> Path:
    return home / ".t3" / "userdata" / "statev2.sqlite"


def t3_child(relationship: object, delegated_from_type: object) -> bool:
    return relationship == "subagent" or delegated_from_type == "object"


def t3_hosts(home: Path) -> dict[str, T3Host]:
    database = t3_database(home)
    if not database.is_file():
        return {}
    try:
        with closing(connect_readonly(database)) as connection:
            rows = connection.execute(
                """
                SELECT json_extract(p.payload_json, '$.nativeThreadRef.nativeId'), t.thread_id,
                       json_extract(t.payload_json, '$.lineage.relationshipToParent'),
                       json_type(t.payload_json, '$.delegatedFrom')
                FROM orchestration_v2_projection_provider_threads p
                JOIN orchestration_v2_projection_threads t ON t.thread_id = p.thread_id
                """
            ).fetchall()
    except UNREADABLE as error:
        print(f"skip T3 host lookup: {error}", file=sys.stderr)
        return {}
    return {
        native_id: T3Host(thread_id, t3_child(relationship, delegated))
        for native_id, thread_id, relationship, delegated in rows
        if isinstance(native_id, str)
    }


def with_t3_host(candidate: Candidate, hosts: Mapping[str, T3Host]) -> Candidate:
    host = hosts.get(candidate.session_id)

    def probe() -> Probe:
        own = candidate.probe()
        if host is None:
            return own
        return replace(
            own, root_session=own.root_session and not host.child, hosted_by_t3=True, t3_thread=host.thread_id
        )

    return replace(candidate, probe=functools.cache(probe))


def t3_candidates(home: Path) -> Iterator[Candidate]:
    database = t3_database(home)
    if not database.is_file():
        return
    with closing(connect_readonly(database)) as connection:
        rows = connection.execute(
            """
            SELECT t.thread_id, t.title, t.updated_at, p.workspace_root,
                   json_extract(t.payload_json, '$.worktreePath'),
                   json_extract(t.payload_json, '$.lineage.relationshipToParent'),
                   json_type(t.payload_json, '$.delegatedFrom')
            FROM orchestration_v2_projection_threads t
            LEFT JOIN projection_projects p ON p.project_id = t.project_id
            WHERE t.deleted_at IS NULL
            """
        ).fetchall()
    for thread_id, title, updated_at, workspace_root, worktree, relationship, delegated in rows:
        child = t3_child(relationship, delegated)
        probe = Probe(workspaces=tuple(path for path in (worktree, workspace_root) if path), root_session=not child)
        yield Candidate(
            source="t3",
            session_id=thread_id,
            updated=parse_time(updated_at or "") or datetime.min.replace(tzinfo=UTC),
            probe=constant(probe),
            load=functools.partial(load_t3, database, thread_id, title or "", child),
        )


def load_t3(database: Path, thread_id: str, title: str, child: bool) -> Transcript:
    with closing(connect_readonly(database)) as connection:
        message_rows = connection.execute(
            """
            SELECT m.role, m.created_at, m.payload_json
            FROM orchestration_v2_projection_messages m
            LEFT JOIN orchestration_v2_projection_runs r ON r.run_id = m.run_id
            WHERE m.thread_id = ? AND COALESCE(r.status, '') != 'rolled_back'
            ORDER BY m.created_at, m.message_id
            """,
            (thread_id,),
        ).fetchall()
        subagent_rows = connection.execute(
            """
            SELECT COALESCE(s.started_at, s.updated_at), s.payload_json, json_extract(c.payload_json, '$.worktreePath')
            FROM orchestration_v2_projection_subagents s
            LEFT JOIN orchestration_v2_projection_runs r ON r.run_id = s.run_id
            LEFT JOIN orchestration_v2_projection_threads c ON c.thread_id = s.child_thread_id
            WHERE s.thread_id = ? AND COALESCE(r.status, '') != 'rolled_back'
            ORDER BY 1, s.subagent_id
            """,
            (thread_id,),
        ).fetchall()
    items: list[Item] = []
    for role, created_at, payload_json in message_rows:
        payload = json.loads(payload_json)
        text = payload.get("text") if isinstance(payload, dict) else None
        if role not in ROLES or not isinstance(text, str):
            continue
        if role == "user":
            if any(key in payload for key in ("idleCompaction", "notification", "delegatedCompletion")):
                continue
            if payload.get("createdBy") != "user" and not child:
                continue
            text = human_text(text)
        collect(items, role, text, created_at)
    for started_at, payload_json, worktree in subagent_rows:
        payload = json.loads(payload_json)
        labels = (
            ("title", payload.get("title")),
            ("origin", payload.get("origin")),
            ("driver", payload.get("driver")),
            ("model", payload.get("model")),
            ("child", payload.get("childThreadId")),
            ("worktree", worktree),
        )
        meta = tuple((label, value) for label, value in labels if isinstance(value, str) and value)
        collect(items, "delegation", payload.get("prompt"), started_at, meta)
    return Transcript(title, tuple(sorted(items, key=lambda item: item.timestamp)))


def claude_candidates(home: Path) -> Iterator[Candidate]:
    for path in (home / ".claude" / "projects").glob("*/*.jsonl"):
        yield claude_candidate(path)


def claude_candidate(path: Path) -> Candidate:
    return Candidate(
        source="claude",
        session_id=path.stem,
        updated=modified_time(path),
        probe=functools.partial(probe_claude, path),
        load=functools.partial(load_claude, path),
    )


def probe_claude(path: Path) -> Probe:
    for record in islice(read_records(path), PROBE_RECORD_LIMIT):
        cwd = record.get("cwd")
        if isinstance(cwd, str):
            entrypoint = record.get("entrypoint")
            return Probe(
                workspaces=(cwd,),
                root_session=not (isinstance(entrypoint, str) and entrypoint.startswith("sdk-")),
                hosted_by_t3=entrypoint == "t3-code",
            )
    return Probe()


def load_claude(path: Path) -> Transcript:
    titles: dict[str, str] = {}
    items: list[Item] = []
    seen: set[object] = set()
    for record in read_records(path, CLAUDE_RECORD):
        kind = record.get("type")
        if kind in CLAUDE_TITLE_FIELDS:
            title = record.get(CLAUDE_TITLE_FIELDS[kind])
            if isinstance(title, str):
                titles[kind] = title
            continue
        message = record.get("message")
        if kind not in ROLES or not isinstance(message, dict):
            continue
        if record.get("isSidechain") or record.get("isMeta") or record.get("isCompactSummary"):
            continue
        # Resumed and rewound sessions append the earlier records again under their original uuid.
        uuid = record.get("uuid")
        if uuid is not None:
            if uuid in seen:
                continue
            seen.add(uuid)
        content = message.get("content")
        text: str | None = text_blocks(content, ("text",))
        if kind == "user":
            origin = record.get("origin")
            if isinstance(origin, dict) and origin.get("kind", "human") != "human":
                continue
            text = human_text(text or "")
        elif message.get("model") == "<synthetic>":
            continue
        collect(items, kind, text, record.get("timestamp"))
        if kind == "assistant":
            collect_tool_delegations(items, content, "tool_use", "input", record.get("timestamp"))
    title = next((titles[kind] for kind in CLAUDE_TITLE_FIELDS if titles.get(kind)), "")
    return Transcript(title, tuple(items))


def codex_candidates(home: Path) -> Iterator[Candidate]:
    codex = home / ".codex"
    paths = chain((codex / "sessions").rglob("*.jsonl*"), (codex / "archived_sessions").glob("*.jsonl*"))
    for path in paths:
        if path.name.endswith((".jsonl", ".jsonl.zst")):
            yield codex_candidate(path)


def codex_candidate(path: Path) -> Candidate:
    match = CODEX_SESSION_ID.search(path.name)
    return Candidate(
        source="codex",
        session_id=match.group(1) if match else path.name.split(".jsonl")[0],
        updated=modified_time(path),
        probe=functools.partial(probe_codex, path),
        load=functools.partial(load_codex, path),
    )


def probe_codex(path: Path) -> Probe:
    for record in islice(read_records(path), PROBE_RECORD_LIMIT):
        payload = record.get("payload")
        if record.get("type") not in ("session_meta", "turn_context") or not isinstance(payload, dict):
            continue
        cwd = payload.get("cwd")
        if not isinstance(cwd, str):
            continue
        return Probe(
            workspaces=(cwd,),
            root_session=isinstance(payload.get("source", ""), str) and payload.get("thread_source") in (None, "user"),
            hosted_by_t3=payload.get("originator") == "T3 Code",
        )
    return Probe()


def load_codex(path: Path) -> Transcript:
    items: list[Item] = []
    for record in read_records(path):
        payload = record.get("payload")
        if record.get("type") != "response_item" or not isinstance(payload, dict):
            continue
        if payload.get("type") == "function_call":
            collect_delegation(items, payload.get("name"), payload.get("arguments"), record.get("timestamp"))
            continue
        role = payload.get("role")
        content = payload.get("content")
        if payload.get("type") != "message" or role not in ROLES or not isinstance(content, list):
            continue
        if role == "assistant":
            collect(items, role, text_blocks(content, ("output_text",)), record.get("timestamp"))
            continue
        metadata = payload.get("internal_chat_message_metadata_passthrough")
        kinds = metadata.get("content_item_kinds") if isinstance(metadata, dict) else None
        kinds = kinds if isinstance(kinds, list) else []
        parts = (
            human_text(text_blocks([item], ("input_text",)))
            for index, item in enumerate(content)
            if index >= len(kinds) or kinds[index] == "user.text"
        )
        collect(items, role, "\n".join(part for part in parts if part), record.get("timestamp"))
    return Transcript("", tuple(items))


def antigravity_candidates(home: Path) -> Iterator[Candidate]:
    roots = chain(
        ((root, False) for root in (home / ".gemini").glob("antigravity*")),
        ((root, True) for root in (home / ".t3" / "userdata" / "providers" / "antigravity").glob("*/antigravity-acp")),
    )
    for root, hosted_by_t3 in roots:
        index = antigravity_index(root)
        for logs in root.glob("brain/*/.system_generated/logs"):
            transcript = next(
                (path for name in ("transcript_full.jsonl", "transcript.jsonl") if (path := logs / name).is_file()),
                None,
            )
            if transcript is not None:
                yield antigravity_candidate(transcript, index, hosted_by_t3)


def antigravity_index(root: Path) -> dict[str, tuple[str, str, str]]:
    database = root / "conversation_summaries.db"
    if not database.is_file():
        return {}
    with closing(connect_readonly(database)) as connection:
        rows = connection.execute(
            "SELECT conversation_id, title, workspace_uris, parent_conversation_id FROM conversation_summaries"
        ).fetchall()
    return {conversation_id: (title, workspace_uris, parent) for conversation_id, title, workspace_uris, parent in rows}


def antigravity_candidate(transcript: Path, index: dict[str, tuple[str, str, str]], hosted_by_t3: bool) -> Candidate:
    conversation_id = transcript.parents[2].name
    title, workspace_uris, parent = index.get(conversation_id, ("", "[]", ""))
    try:
        uris = json.loads(workspace_uris)
    except json.JSONDecodeError:
        uris = []
    workspaces = tuple(
        unquote(urlparse(uri).path) if uri.startswith("file://") else uri for uri in uris if isinstance(uri, str)
    )
    probe = Probe(workspaces=workspaces, root_session=not parent, hosted_by_t3=hosted_by_t3)
    return Candidate(
        source="antigravity",
        session_id=conversation_id,
        updated=modified_time(transcript),
        probe=constant(probe),
        load=functools.partial(load_antigravity, transcript, title),
    )


def load_antigravity(path: Path, title: str) -> Transcript:
    items: list[Item] = []
    for record in read_records(path):
        content = record.get("content")
        content = content if isinstance(content, str) else ""
        if record.get("type") == "USER_INPUT":
            request = WRAPPER_BLOCK.sub("", unwrap(content, "USER_REQUEST"))
            collect(items, "user", human_text(unwrap(request, "user_request")), record.get("created_at"))
        elif record.get("type") == "PLANNER_RESPONSE":
            collect(items, "assistant", content, record.get("created_at"))
            calls = record.get("tool_calls")
            for call in calls if isinstance(calls, list) else ():
                if isinstance(call, dict):
                    collect_delegation(items, call.get("name"), call.get("args"), record.get("created_at"))
    return Transcript(title, tuple(items))


def pi_candidates(home: Path) -> Iterator[Candidate]:
    for path in (home / ".pi" / "agent" / "sessions").glob("*/*.jsonl"):
        yield pi_candidate(path)


def pi_candidate(path: Path) -> Candidate:
    return Candidate(
        source="pi",
        session_id=path.stem.rsplit("_", 1)[-1],
        updated=modified_time(path),
        probe=functools.partial(probe_pi, path),
        load=functools.partial(load_pi, path),
    )


def probe_pi(path: Path) -> Probe:
    for record in islice(read_records(path), PROBE_RECORD_LIMIT):
        cwd = record.get("cwd")
        if record.get("type") == "session" and isinstance(cwd, str):
            return Probe(workspaces=(cwd,))
    return Probe()


def load_pi(path: Path) -> Transcript:
    title = ""
    items: list[Item] = []
    for record in read_records(path):
        if record.get("type") == "session_info" and isinstance(record.get("name"), str):
            title = record["name"]
        message = record.get("message")
        if record.get("type") != "message" or not isinstance(message, dict) or message.get("role") not in ROLES:
            continue
        content = message.get("content")
        text: str | None = text_blocks(content, ("text",))
        if message["role"] == "user":
            text = human_text(text or "")
        collect(items, message["role"], text, record.get("timestamp"))
        if message["role"] == "assistant":
            collect_tool_delegations(items, content, "toolCall", "arguments", record.get("timestamp"))
    return Transcript(title, tuple(items))


SOURCES: dict[str, Callable[[Path], Iterator[Candidate]]] = {
    "t3": t3_candidates,
    "claude": claude_candidates,
    "codex": codex_candidates,
    "antigravity": antigravity_candidates,
    "pi": pi_candidates,
}


def candidate_for_file(path: Path) -> Candidate:
    first = next(read_records(path), None)
    if first is None:
        raise SliceError(f"no JSONL records in {path}")
    if first.get("type") == "session_meta":
        return codex_candidate(path)
    if first.get("type") == "session":
        return pi_candidate(path)
    if "step_index" in first:
        return antigravity_candidate(path, antigravity_index(path.parents[4]), hosted_by_t3=False)
    return claude_candidate(path)


@dataclass(frozen=True)
class Checkout:
    root: Path
    common_dir: Path
    linked_worktree: bool


@functools.cache
def git_checkout(path: Path) -> Checkout | None:
    for directory in (path, *path.parents):
        dot_git = directory / ".git"
        try:
            if dot_git.is_dir():
                return Checkout(directory, dot_git.resolve(), linked_worktree=False)
            if not dot_git.is_file():
                continue
            pointer = dot_git.read_text(encoding="utf-8").strip()
            if not pointer.startswith("gitdir:"):
                return None
            git_dir = (directory / pointer.removeprefix("gitdir:").strip()).resolve()
            common = git_dir / "commondir"
            if not common.is_file():
                return Checkout(directory, git_dir, linked_worktree=False)
            common_dir = (git_dir / common.read_text(encoding="utf-8").strip()).resolve()
            return Checkout(directory, common_dir, linked_worktree=git_dir.parent.name == "worktrees")
        except OSError:
            return None
    return None


@dataclass(frozen=True)
class RepoMatcher:
    name: str
    roots: tuple[Path, ...]
    common_dir: Path | None
    worktree_only: bool = False

    @classmethod
    def parse(cls, value: str) -> RepoMatcher:
        path = Path(value).expanduser()
        if not path.is_dir():
            return cls(name=Path(value).name, roots=(), common_dir=None)
        spellings = tuple(dict.fromkeys((path.resolve(), path.absolute())))
        checkout = git_checkout(spellings[0])
        if checkout is None:
            return cls(name=spellings[0].name, roots=spellings, common_dir=None)
        if checkout.linked_worktree:
            roots = tuple(dict.fromkeys(found.root for spelling in spellings if (found := git_checkout(spelling))))
            return cls(name=checkout.root.name, roots=roots, common_dir=None, worktree_only=True)
        root = checkout.common_dir.parent if checkout.common_dir.name == ".git" else spellings[0]
        return cls(name=root.name, roots=tuple(dict.fromkeys((root, *spellings))), common_dir=checkout.common_dir)

    def matches(self, workspace: str) -> bool:
        if not workspace:
            return False
        path = Path(workspace)
        if self.worktree_only:
            return any(path.is_relative_to(root) for root in self.roots)
        if not self.roots:
            return any(part in (self.name, f"{self.name}-worktrees") for part in path.parts)
        if any(
            path.is_relative_to(root) or path.is_relative_to(root.with_name(f"{root.name}-worktrees"))
            for root in self.roots
        ):
            return True
        if any(pair == ("worktrees", self.name) for pair in pairwise(path.parts)):
            return True
        checkout = git_checkout(path) if self.common_dir is not None else None
        return checkout is not None and checkout.common_dir == self.common_dir


def id_matches(session_id: str, wanted: str) -> bool:
    return session_id == wanted or (len(wanted) >= MIN_ID_PREFIX and session_id.startswith(wanted))


def discover(home: Path, source: str) -> list[Candidate]:
    candidates: list[Candidate] = []
    for name in SOURCES if source == "all" else (source,):
        try:
            candidates.extend(SOURCES[name](home))
        except UNREADABLE as error:
            print(f"skip source {name}: {error}", file=sys.stderr)
    hosts = t3_hosts(home)
    return sorted(
        (with_t3_host(candidate, hosts) for candidate in candidates),
        key=lambda candidate: candidate.updated,
        reverse=True,
    )


def assemble(candidate: Candidate) -> Session:
    probe = candidate.probe()
    transcript = candidate.load()
    first_user = next((item.text for item in transcript.items if item.role == "user"), "")
    return Session(
        source=candidate.source,
        session_id=candidate.session_id,
        title=transcript.title or summarize(first_user),
        session_kind="root" if probe.root_session else "child",
        t3_thread=probe.t3_thread,
        workspaces=probe.workspaces,
        updated=candidate.updated,
        items=transcript.items,
    )


def select_sessions(
    candidates: Sequence[Candidate],
    matcher: RepoMatcher | None,
    exclude_ids: Sequence[str],
    source: str,
    include_children: bool,
) -> Iterator[Session]:
    include_hosted = source != "all" or not any(candidate.source == "t3" for candidate in candidates)
    for candidate in candidates:
        if any(id_matches(candidate.session_id, excluded) for excluded in exclude_ids):
            continue
        try:
            probe = candidate.probe()
            if (not probe.root_session and not include_children) or (probe.hosted_by_t3 and not include_hosted):
                continue
            if matcher is not None and not any(matcher.matches(workspace) for workspace in probe.workspaces):
                continue
            session = assemble(candidate)
        except UNREADABLE as error:
            print(f"skip {candidate.source}:{candidate.session_id}: {error}", file=sys.stderr)
            continue
        if session.count("user"):
            yield session


def resolve_target(target: str, home: Path, source: str) -> Session:
    path = Path(target).expanduser()
    if path.is_file():
        return assemble(with_t3_host(candidate_for_file(path), t3_hosts(home)))
    matches = [candidate for candidate in discover(home, source) if id_matches(candidate.session_id, target)]
    session_ids = sorted({candidate.session_id for candidate in matches})
    if not session_ids:
        raise SliceError(f"no session matches {target!r}")
    if len(session_ids) > 1:
        raise SliceError(f"{target!r} is ambiguous: {', '.join(session_ids)}")
    return assemble(matches[0])


def resolve_session(target: str | None, args: argparse.Namespace, home: Path) -> Session:
    if target:
        return resolve_target(target, home, args.source)
    if not args.repo:
        raise SliceError(f"{args.command} needs a target ID or path, or --repo")
    matcher = RepoMatcher.parse(args.repo)
    candidates = discover(home, args.source)
    preferences = (False, True) if args.include_children or matcher.worktree_only else (False,)
    for include_children in preferences:
        found = next(select_sessions(candidates, matcher, args.exclude_id, args.source, include_children), None)
        if found is not None:
            return found
    raise SliceError(f"no session matches --repo {args.repo!r}")


def clip_middle(text: str, limit: int, index: int) -> str:
    if not limit or len(text) <= limit:
        return text
    head = limit * 2 // 5
    tail = limit - head
    return f"{text[:head]}\n…[+{len(text) - limit} chars omitted; use around #{index}]…\n{text[-tail:]}"


def entry(index: int, item: Item, text: str, **extra: object) -> dict[str, object]:
    return {
        "index": index,
        "role": item.role,
        "timestamp": format_time(item.timestamp) if item.timestamp else "",
        "chars": len(item.text),
        "clipped": text != item.text,
        "meta": dict(item.meta),
        "text": text,
        **extra,
    }


def build_slice(session: Session, head: int, tail: int, context_chars: int, max_chars: int) -> dict[str, object]:
    indexed = list(enumerate(session.items, start=1))
    rest = indexed[head:]
    recent = rest[max(len(rest) - tail, 0) :]
    middle = rest[: len(rest) - len(recent)]

    def shown(index: int, item: Item) -> dict[str, object]:
        if item.role == "delegation":
            return entry(index, item, summarize(item.text, context_chars) if context_chars else "")
        return entry(index, item, clip_middle(item.text, max_chars, index))

    def reduced(run: Sequence[tuple[int, Item]]) -> dict[str, object]:
        index, last = run[-1]
        span = {"first": run[0][0], "last": index, "messages": len(run)}
        if not context_chars or len(last.text) <= context_chars:
            return entry(index, last, last.text if context_chars else "", assistant_run=span)
        return entry(index, last, f"…{last.text[-context_chars:]}", assistant_run=span)

    trajectory: list[dict[str, object]] = []
    run: list[tuple[int, Item]] = []
    for index, item in middle:
        if item.role == "assistant":
            run.append((index, item))
            continue
        if run:
            trajectory.append(reduced(run))
            run = []
        trajectory.append(shown(index, item))
    if run:
        trajectory.append(reduced(run))

    return {
        "session": session.summary(),
        "initial_window": [shown(index, item) for index, item in indexed[:head]],
        "human_trajectory": trajectory,
        "recent_window": [shown(index, item) for index, item in recent],
    }


def build_around(session: Session, index: int, before: int, after: int, max_chars: int) -> dict[str, object]:
    if not 1 <= index <= len(session.items):
        raise SliceError(f"index #{index} is outside #1..#{len(session.items)}")
    first = max(index - before, 1)
    window = islice(enumerate(session.items, start=1), first - 1, index + after)
    return {
        "session": session.summary(),
        "target": index,
        "items": [
            entry(position, item, clip_middle(item.text, max_chars, position), target=position == index)
            for position, item in window
        ],
    }


def render_header(heading: str, session: Mapping[str, object]) -> list[str]:
    child = session["session_kind"] == "child"
    kind = "child (delegated/subagent) — user items are orchestrator briefs, not human intent" if child else "root"
    workspaces = session["workspaces"]
    assert isinstance(workspaces, list)
    return [
        f"# {heading}: {session['title']}",
        "",
        f"- Source: {session['source']}",
        f"- ID: {session['id']}",
        f"- Kind: {kind}",
        *([f"- Hosted by T3 thread: {session['t3_thread']}"] if session["t3_thread"] else []),
        f"- Workspaces: {', '.join(workspaces) or '(unknown)'}",
        f"- Started: {session['started']} · Updated: {session['updated']}",
        f"- Items: {session['user_messages']} user, {session['assistant_messages']} assistant,"
        f" {session['delegations']} delegation (#1..#{session['items']})",
    ]


def render_entry(item: Mapping[str, object]) -> list[str]:
    stamp = f" · {item['timestamp']}" if item["timestamp"] else ""
    meta = item["meta"]
    text = item["text"]
    assert isinstance(meta, dict) and isinstance(text, str)
    clipped = item["clipped"]
    run = item.get("assistant_run")
    if isinstance(run, dict):
        many = run["messages"] > 1
        span = f"#{run['first']}..#{run['last']}" if many else f"#{run['last']}"
        role = f"{run['messages']} assistant messages" if many else "assistant"
        shown = "complete" if not clipped else "tail" if text else "omitted"
        heading = f"### [{span}] {role}{stamp} ({f'#{run['last']} ' if many else ''}{shown}, {item['chars']} chars)"
    elif item["role"] == "delegation":
        visible = meta if not clipped else {label: meta[label] for label in meta if label in DELEGATION_SUMMARY_META}
        labels = [f"{label}={value}" for label, value in visible.items()]
        size = f"{item['chars']} chars" + (f"; full brief: around #{item['index']}" if clipped else "")
        heading = f"### [#{item['index']}] delegation{stamp} ({', '.join((*labels, size))})"
    else:
        heading = f"### [#{item['index']}] {item['role']}{stamp}"
    return ["", heading + (" ← target" if item.get("target") else ""), *(["", text] if text else [])]


def render_slice(view: Mapping[str, object]) -> str:
    session = view["session"]
    assert isinstance(session, dict)
    lines = render_header("Session Slice", session)
    sections = (
        ("Initial Window", "initial_window"),
        ("Human Trajectory", "human_trajectory"),
        ("Recent Window", "recent_window"),
    )
    for heading, key in sections:
        entries = view[key]
        assert isinstance(entries, list)
        lines += ["", f"## {heading}"]
        if not entries:
            lines += ["", "(none)"]
        for item in entries:
            lines += render_entry(item)
    return "\n".join(lines) + "\n"


def render_around(view: Mapping[str, object]) -> str:
    session = view["session"]
    entries = view["items"]
    assert isinstance(session, dict) and isinstance(entries, list)
    lines = render_header(f"Session Around #{view['target']}", session)
    for item in entries:
        lines += render_entry(item)
    return "\n".join(lines) + "\n"


def render_rows(rows: Sequence[Mapping[str, object]]) -> str:
    lines = []
    for row in rows:
        workspaces = row["workspaces"]
        assert isinstance(workspaces, list)
        counts = f"{row['user_messages']}u/{row['assistant_messages']}a/{row['delegations']}d"
        lines.append(
            f"{row['updated']}  {row['source']:<11}  {row['session_kind']:<5}  {row['id']}  {counts}  "
            f"{workspaces[0] if workspaces else '-'}  {row['title']}\n"
        )
    return "".join(lines)


def emit(view: object, as_json: bool, render: Callable[..., str]) -> str:
    return json.dumps(view, ensure_ascii=False, indent=2) + "\n" if as_json else render(view)


def run_list(args: argparse.Namespace, home: Path) -> str:
    matcher = RepoMatcher.parse(args.repo) if args.repo else None
    include_children = args.include_children or (matcher is not None and matcher.worktree_only)
    sessions = select_sessions(discover(home, args.source), matcher, args.exclude_id, args.source, include_children)
    return emit([session.summary() for session in islice(sessions, args.limit)], args.json, render_rows)


def run_slice(args: argparse.Namespace, home: Path) -> str:
    session = resolve_session(args.target, args, home)
    view = build_slice(session, args.head, args.tail, args.context_chars, args.max_chars)
    return emit(view, args.json, render_slice)


def run_around(args: argparse.Namespace, home: Path) -> str:
    *target, index = args.target_and_index
    if len(target) > 1:
        raise SliceError("around takes <target> <index>, or <index> with --repo")
    if not index.removeprefix("#").isdecimal():
        raise SliceError(f"around index must be a positive integer, got {index!r}")
    session = resolve_session(target[0] if target else None, args, home)
    view = build_around(session, int(index.removeprefix("#")), args.before, args.after, args.max_chars)
    return emit(view, args.json, render_around)


def non_negative(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="List local agent sessions, print one session's human trajectory, and inspect items in full."
    )
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--repo",
        help="repository path or name (matches subdirectories and worktrees),"
        " or a linked worktree path (matches only that worktree, child sessions included)",
    )
    shared.add_argument("--source", choices=("all", *SOURCES), default="all")
    shared.add_argument("--exclude-id", action="append", default=[], metavar="ID", help="session ID or prefix to skip")
    shared.add_argument("--include-children", action="store_true", help="also match delegated and subagent sessions")
    shared.add_argument("--json", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    list_parser = commands.add_parser("list", parents=[shared], help="newest-first sessions")
    list_parser.add_argument("--limit", type=non_negative, default=15)
    list_parser.set_defaults(run=run_list)

    slice_parser = commands.add_parser(
        "slice", parents=[shared], help="every user and delegation item, with assistant context"
    )
    slice_parser.add_argument("target", nargs="?", help="session ID, ID prefix, or transcript file path")
    slice_parser.add_argument("--head", type=non_negative, default=4, help="items in the initial window")
    slice_parser.add_argument("--tail", type=non_negative, default=6, help="items in the recent window")
    slice_parser.add_argument(
        "--context-chars",
        type=non_negative,
        default=500,
        help="assistant tail before each middle user item, and delegation preview; 0 disables both",
    )
    slice_parser.add_argument("--max-chars", type=non_negative, default=3000, help="per-item limit; 0 disables it")
    slice_parser.set_defaults(run=run_slice)

    around_parser = commands.add_parser("around", parents=[shared], help="unclipped items around one index")
    around_parser.add_argument(
        "target_and_index", nargs="+", metavar="[target] index", help="item index, after a target unless --repo is set"
    )
    around_parser.add_argument("--before", type=non_negative, default=2, help="items before the index")
    around_parser.add_argument("--after", type=non_negative, default=2, help="items after the index")
    around_parser.add_argument("--max-chars", type=non_negative, default=0, help="per-item limit; 0 disables it")
    around_parser.set_defaults(run=run_around)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        output = args.run(args, Path.home())
    except SliceError as error:
        print(f"slice_session: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
