# Diff Scope

Use the first applicable mode. Explicit paths handled in `SKILL.md` take precedence over all flags.

| Mode | Targets and context |
| --- | --- |
| `--base=<ref>` | Paths and diff from `git diff --name-status -z <ref>...HEAD` and `git diff <ref>...HEAD`; exclude unrelated local changes. |
| `--staged` / `--cached` | Staged paths and staged diff: `git diff --cached --name-status -z` and `git diff --cached`. |
| Default | Union of unstaged, staged, and untracked paths (`git diff --name-status -z`, `git diff --cached --name-status -z`, `git ls-files --others --exclude-standard -z`). Read both diffs and untracked contents. |

If no targets match, report empty scope and stop—do not fall back to arbitrary untouched files.

Handle renames and deletions from name-status output; a deleted file is context, not an editable target. Use repository-root-relative paths and never overwrite pre-existing unrelated local changes.
