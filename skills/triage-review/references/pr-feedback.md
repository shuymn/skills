# Collect PR Feedback

Resolve a URL to `<owner>`, `<repo>`, and `<number>` (`gh repo view` / `gh pr view` when omitted), confirm the local checkout matches the PR before editing, and fetch all pages of metadata, files, reviews, and comments:

```bash
gh api repos/<owner>/<repo>/pulls/<number>
gh api --paginate repos/<owner>/<repo>/pulls/<number>/files
gh api --paginate repos/<owner>/<repo>/issues/<number>/comments
gh api --paginate repos/<owner>/<repo>/pulls/<number>/reviews
gh api --paginate repos/<owner>/<repo>/pulls/<number>/comments
```

Retain comment IDs, URLs, author logins, paths, line positions, and `in_reply_to_id` so inline replies target the root thread comment, treating outdated line numbers as hints against current code. Collect automated AI code-reviewer comments (such as Copilot, Codex, Gemini, or Devin review bots) while excluding human reviewers and non-review CI status bots. Report API/access errors explicitly rather than claiming no AI comments exist.
