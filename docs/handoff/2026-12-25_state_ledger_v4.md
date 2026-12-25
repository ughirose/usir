# 状態遷移台帳 v4 (2026-12-25, 記入者: Claude Code)

## 決定事項
- 1 回の設定保存の遷移は、全件記録するか 1 件も記録しない（`scripts/viewer/state_ledger.py` の `_append_batch()`）。
- 追記時の検証は、検証済みバイト列の SHA-256 が一致した時だけ増えた行に絞る（`_resume()`）。`verify_ledger()` は常に全件を検証する。
- 壊れた台帳は自動で直さない。`python scripts/viewer/state_ledger.py repair <台帳>` で内容を確認し、`--apply` で直す。
- 実測値とテスト結果は `docs/reports/2026-12-25_state_ledger_v4.md`。

## 未完了
- 台帳と控えの両方を書き換えた場合は検出できない。
- ブラウザ画面での操作と 8080 への反映は未検証。

## 次の一手
- 8080 へ反映する時に、設定の保存と警告の表示を画面で確認する。
