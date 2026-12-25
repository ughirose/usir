# 負の知識台帳 v7 (2026-12-25, 記入者: Claude Code)

## 決定事項
- ハッシュ付きの診断記録は、作品・規則・ハッシュで照合し `ref` を使わない（`scripts/viewer/negative_ledger.py` の `match_diagnostic`）。
- 同じ回で同一入力に `real` があれば、`not_real` を追記しない（`scripts/viewer/judge_pipeline.py` の `record`、`conflicts`）。
- `unclear` の I070 は、同一入力の棄却3件により除外される。台帳は277件のまま変更なし。
- 詳細: `docs/reports/2026-12-25_negative_ledger_v7.md`

## 未完了
- 棄却の根拠は AI の回答だけで、正しさは未確認（陽性対照を入れた判定者の確認をしていない）。

## 次の一手
- 進める場合は、陽性対照を混ぜた盲検で判定者の検出力を測る。
