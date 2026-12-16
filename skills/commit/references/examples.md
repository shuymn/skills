# Partial Staging

When only part of a modified file belongs in the current commit, apply an edited patch to the index so unstaged working-tree edits and pre-existing index entries stay intact:

```bash
patch=$(mktemp)
git diff -- path/to/file > "$patch"
# Edit $patch to keep only intended hunks (preserving valid hunk line counts), then stage:
git apply --check --cached "$patch"
git apply --cached "$patch"
rm -f "$patch"
git diff --cached
```

If patch validation fails, regenerate from the current diff and retry rather than falling back to staging the whole file or discarding working-tree edits. Ask for direction only if recovery would alter pre-existing staging of uncertain ownership.
