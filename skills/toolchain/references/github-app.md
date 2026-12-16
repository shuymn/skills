# Creating a GitHub App from a Manifest

Create repository GitHub Apps from a manifest rather than asking the human to click through permission checkboxes manually, keeping permissions reproducible and auditable.

1. In a scratch directory outside the repository, create `manifest.json` and a minimal `create-app.html` form that submits it:
   - `manifest.json`: set `name` to `<repo>-maintainer`, `url` and `redirect_url` to the repository URL, `public: false`, `hook_attributes` to `{"url": "<repo URL>", "active": false}`, `default_events: []`, and `default_permissions` strictly to the permissions required by the workflow (e.g., `contents: "write"` and `pull_requests: "write"` for PR automation).
   - `create-app.html`: a single `<form method="post" action="https://github.com/settings/apps/new?state=<token>">` with a hidden `manifest` input carrying the serialized manifest JSON.
2. Ask the human to open `create-app.html`, confirm creation on GitHub, and paste back the one-time `code` parameter from the redirect URL (valid for 1 hour).
3. Exchange `POST /app-manifests/{code}/conversions` for the App credentials and register `APP_CLIENT_ID` (`client_id`) as a repository variable and `APP_PRIVATE_KEY` (`pem`) as a repository secret. Never print or write the private key to disk, and never pass the JSON response through shell variables or `echo` (zsh `echo` expands `\n` sequences inside `pem`, corrupting the JSON and burning the single-use `code`). Pipe `gh api` directly into a single isolated Python invocation:
   ```sh
   gh api -X POST "app-manifests/<code>/conversions" | uv run python -I -c '
   import json, subprocess, sys
   data = json.load(sys.stdin)
   repo = "<owner>/<repo>"
   subprocess.run(["gh", "variable", "set", "APP_CLIENT_ID", "-R", repo, "--body", data["client_id"]], check=True)
   subprocess.run(["gh", "secret", "set", "APP_PRIVATE_KEY", "-R", repo], input=data["pem"], text=True, check=True)
   '
   ```
4. Ask the human to install the App at `https://github.com/apps/<slug>/installations/new` with **Only select repositories** scoped to that repository alone.
