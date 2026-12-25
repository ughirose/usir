# 負の知識台帳 v8 (2026-12-25, 記入者: Claude Code)

## 決定事項
- 陽性対照を混ぜた盲検で判定者（Sonnet）を測定した。検出 21/24（事前の基準 20 以上で合格）、原文のままの棄却済み項目は 24/24 が再び `not_real`。
- `scripts/viewer/judge_pipeline.py` に `prepare --positives` を追加。`record` は検出が `pass_min` 未満なら何も書かない。指定は任意。
- 台帳は277件のまま変更なし。
- 詳細: `docs/reports/2026-12-25_negative_ledger_v8.md`、証跡: `scripts/viewer/measure_ledger_v8/`

## 未完了
- 陽性は AI が書いた合成の矛盾で、自然に起きる誤りの検出率は未測定。人間の判定もない。
- 鍵の I012 は作問の誤り（指摘と無関係な閉じ括弧を消した）。鍵を再利用する場合は直す。

## 次の一手
- 進める場合は、棄却済み項目の一部を人間が判定し、AI の判定と突き合わせる。
