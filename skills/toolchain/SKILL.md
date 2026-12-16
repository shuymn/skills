---
name: toolchain
description: Use when adding or pinning a tool or runtime version, bootstrapping a personal repository, or setting up CI and GitHub Actions.
allowed-tools: [Bash, Read, Edit, Write, Grep, Glob]
---

# Toolchain

## Source of Truth

Global tool choices and version policies follow `shuymn/dotfiles`: `~/.config/mise/config.toml` and daily CLIs managed via Nix. Prefer tools already declared there. When introducing a tool not present there, verify the latest stable release from primary sources and report the selection rationale.

## Adding Tools to an Existing Repository

- **Repository uses mise (`mise.toml` exists):** Declare a major-version range in `mise.toml` (e.g., `node = "24"`), run `mise lock`, and include `mise.lock` in the commit.
- **Repository does not use mise:** If another mechanism already pins tools (such as a Nix flake `devShell`), add the tool there. Otherwise (legacy personal repositories or work repositories), do not introduce a tracked `mise.toml`; pin locally in `mise.local.toml` with `mise lock --local`.

## New Personal Repositories

Cross-repository consistency takes priority over vendor defaults:

- **Version pinning:** Pin via `mise.toml` major ranges plus `mise.lock` (`locked = true`). Avoid language-specific version files unless an external build platform reads only those files (e.g., `.node-version`); in that exception, keep the version solely in that file, configure `idiomatic_version_file_enable_tools` so mise reads it while still locking `mise.lock`, and disable Renovate's duplicate language-file manager (such as `nodenv`). Keep Renovate's `mise` manager disabled and run a daily `mise-update` workflow (`mise lock --bump`) modeled on `shuymn/dotfiles`'s `.github/workflows/mise-update.yml`.
- **Deployment:** Never deploy directly from `main`, which receives continuous dependency updates. Fast-forward an immutable `release` branch to the release tag via workflow only when a `release-please` PR merges, point deployment targets exclusively at `release`, restrict `release` branch mutations to the release GitHub App via rulesets, and enable `release_immutability`.
- **Local checks:** Run via `lefthook`. Pin security and GitHub Actions linters (`actionlint`, `ghalint`, `betterleaks`) in `mise` so local hooks and CI run identical binaries.
- **GitHub repository settings:** Declare merge strategies, rulesets, allowed Actions, and security settings in `.github/infra.yaml` (modeled on `shuymn/octo-translator`) and review `gh-infra` (`mise.toml`-pinned) `plan` output before `apply`. Never mutate repository settings ad hoc via `gh api`, which leaves configuration untracked and invisible to drift checks.
- **JavaScript / TypeScript:** Use `pnpm` (pinned via `mise`; never `npm` or `yarn`), `oxlint`, and `oxfmt`. For Cloudflare Workers types, do not commit generated `wrangler types` output; add `@cloudflare/workers-types` to `tsconfig.json` `types` and declare only used bindings in a handwritten `src/env.d.ts` (`declare namespace Cloudflare { interface Env { ... } }`).

## GitHub Actions App Tokens

Pass `client-id: ${{ vars.APP_CLIENT_ID }}` and `private-key: ${{ secrets.APP_PRIVATE_KEY }}` to `actions/create-github-app-token`; do not use deprecated `app-id` / `APP_ID` (deprecated in `create-github-app-token` v3.2.0). Create a dedicated least-privilege GitHub App per repository from a manifest following [github-app.md](references/github-app.md).
