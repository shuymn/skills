---
name: doc-vocabulary
description: Use when writing, editing, or proofreading technical documentation (README.md, docs/**, design docs) or agent-facing instructions (AGENTS.md, skills) to enforce unified technical vocabulary, reader-appropriate density, and unambiguous Japanese terminology.
allowed-tools: [Read, Edit, Write, Grep, Glob]
---

# Document Vocabulary

Keep technical documentation and agent-facing instructions consistent, self-contained for their actual reader, and free of literary or ad-hoc paraphrases.

## Reader Density and In-Place Maintenance

1. **Unify terms first:** Use one standard technical term per concept across the repository, and split overloaded words into distinct terms.
2. **Scope to the actual reader** (`human`, `agent`, or both—do not infer from file extension alone; an issue for end users differs from an agent tracking issue):
   - **Human reader:** Self-contained and readable without session history or internal work logs.
   - **Agent reader:** Only non-obvious constraints, boundaries, conventions, or handoff state that cannot be inferred from code, config, Git history, tests, or general pretraining; omit volatile inventories and implementation walkthroughs.
3. **Update in place:** Rewrite changed facts and decisions to the current conclusion instead of appending dated history or review diaries (keep a rejected option only when it clarifies why the current boundary exists).
4. **Preserve decision boundaries (no lost judgment):** Never narrow or blur applicability conditions during rewrites (e.g., keep exact scope qualifiers, keep "all subagents" distinct from a single worker role, and mark non-exhaustive parenthetical examples explicitly with `e.g.` / `例:`). Include a `Why` only when it defines where a rule stops applying.

## Japanese Technical Terminology

Prefer established technical terms over literary or calqued Japanese paraphrases:

| Avoid | Prefer |
| --- | --- |
| `木`（Git / working tree） | `作業ツリー` / `ツリー` |
| `パーサーの木` | `パーサーの構文木や DOM ツリー` |
| `リポジトリの根` | `リポジトリのルート` |
| `ワークツリー` | `worktree` |
| `清潔`（`git status`） | `クリーン` |
| `自分の変えていない塊` | `自分の変更に由来しない差分（hunk）` |
| `控え` | `バックアップ` |
| `指紋` | `ハッシュ` |
| `背景` / `前面`（実行形態） | `バックグラウンド` / `フォアグラウンド` |
| `見回り` / `待つコマンド` | `ポーリング` / `待機コマンド` |
| `文脈`（LLM context） | `コンテキスト` |
| `委譲` | `委任` |
| `立てる`（agent・session / issue） | `起動する` / `起票する` |
| `道具` / `道具立て` | `ツール` / `ツールチェーン` |
| `版`（version） | `バージョン` |
| `既定` / `既定値` | `デフォルト` / `デフォルト値` |
| `資源` | `リソース` |
| `秘密`（設定値。`秘密鍵` はそのまま） | `シークレット` |
| `端の場合` / `端の入力` | `エッジケース` |
| `性質ベースのテスト` | `プロパティベーステスト` |
| `状態モデルの網羅検査` | `モデル検査` |
| `表`（SQL table） | `テーブル` |
| `fixture`（和文中の英単語混在） | `フィクスチャ` |
| `テスト実行口` / `起動口` / `口` | `テストランナー` / `エントリポイント` / `ラッパー` |
| `定番の手` / `変則的な手` | `標準的な手法` / `非標準の手法` |
| `手当て` | `対処` |
| `赤` / `緑`（テスト・CI 結果） | `失敗` / `パス`（`CI 失敗` / `CI 成功`） |
| `揺れ` / `数字`（計測値） | `ばらつき` / `数値` |
| `腐り方` | `劣化パターン` |

### Disambiguating Overloaded Japanese Words

Do not mechanically global-replace polysemous words; split by meaning:

- `経路`: critical path → `クリティカルパス`, HTTP route → `エンドポイント`, code branch → `パス`, creation-to-teardown → `ライフサイクル`.
- `段`: procedure unit → `ステップ` / `フェーズ`, strength/tier → `レベル`.
- `コメント`: GitHub discussion → `Issue/PR コメント` (or `レビューコメント`), source annotation → `コードコメント` (never bare `コメント` where both appear).
- `設計書` vs. `実装計画`: persistent repository architecture docs (`docs/**`) → `設計書`; per-change/per-PR task plan → `実装計画`.

## Workflow

1. Scan target Markdown files for paraphrased terms, overloaded words, diary-style history appendices, and reader-mismatched detail.
2. For review-only requests, report findings and proposed replacements without editing. For authoring or editing requests, rewrite in place while preserving exact applicability conditions, update any cross-file heading/path links, and verify links and `git diff --check`.
