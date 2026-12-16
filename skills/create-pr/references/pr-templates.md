# PR Body Templates

Fallback templates for repositories without `.github/pull_request_template.md`.
Keep the body concise and self-contained for a reader without session context. Delete sections that would only repeat the diff or say "none", and never invent post-hoc rationales when `Why` is unclear.

## Standard Format (English)

```markdown
## Summary
[1-3 concise bullets or sentences covering the user-visible or contract-relevant changes]

## Why
[The problem, chosen boundary/invariants, and key trade-off or deliberately excluded alternative not obvious from the diff]

## Testing
- [Command or manual check actually run and its outcome; note unverified limits honestly]
```

Add only when relevant:

```markdown
## Reviewer Notes
- [Entry point for review, known limitation, rollout constraint, or breaking change]
```

## Standard Format (Japanese / --japanese)

```markdown
## 概要
[利用者やレビュアーに重要な変更を1-3個の簡潔な箇条書きまたは文で説明]

## 背景
[差分だけでは分からない課題、選んだ境界・不変条件、意図的に採らなかった選択肢やトレードオフ]

## テスト
- [実際に実行したコマンド/手動確認と結果。未検証の制約があれば明記]
```

必要な場合のみ追加:

```markdown
## レビュアー向けメモ
- [最初に見る場所、既知の制約、ロールアウト条件、破壊的変更]
```
