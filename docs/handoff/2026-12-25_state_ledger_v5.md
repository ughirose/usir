# 状態遷移台帳 v5 (2026-12-25, 記入者: Claude Code)

## 決定事項
- 別の場所の控えは、環境変数 `USIR_STATE_LEDGER_ANCHOR_DIR` を指定した時だけ働く（`scripts/viewer/state_ledger.py` の `anchor_path()`）。既定では無効。
- 控えに書けなくても台帳への追記は成功とする（`_add_anchor()`）。控えの破損や矛盾は追記を拒否する。
- 台帳が控えと合わない時の `repair --apply` は、`--accept-ledger` を必須とする。
- 実測値とテスト結果は `docs/reports/2026-12-25_state_ledger_v5.md`。

## 未完了
- 別の場所の控えは、実運用では有効にしていない。
- Google Drive・ネットワークドライブ上での動作は未検証。

## 次の一手
- なし（利用者の入力待ち）。再開の条件は `docs/reports/2026-12-25_state_ledger_next_v1.md` 第5節。
- 訂正: 以前ここに書いた「8080 へ反映する時に控えの置き場所を決める」は誤り。8080 は Plotailor で、この台帳とは接続されていない。台帳を使う画面は `scripts/viewer/viewer_cli.py serve`。
