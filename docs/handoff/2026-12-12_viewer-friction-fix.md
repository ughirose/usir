# ビューア摩擦 U-004〜U-007 の対応 (2026-12-12, 記入者: Claude Code)

## 決定事項
- U-004・U-005・U-006 を修正し main に合流（PR #1、`c630da8`、main CI 成功）。
- 詳細: `docs/reports/2026-12-12_viewer_friction_fix_v1.md`

## 未完了
- U-007（人物の候補の誤り）は未修正。判断事項はレポート §4。
- `test_viewer_title_contrast.py::test_cli_title_option` は PYTHONUTF8 なしの Windows で失敗する（今回の変更前から）。
- 常用の `C:\dev\usir-main` は `5d07d97` のまま。

## 次の一手
- U-007 の扱いを利用者が決める（保留か、測定なしで規則を入れるか）。

## 追記: U-007 の対応 (2026-12-12)
- 会話文の中にしか出ない人物の初期チェックを外した (v20、PR #3、`f0b5baa`、main CI 成功)。利用者の選択。
- 「トロッコ」と、地の文で言及されるだけの人物は直っていない。詳細: `docs/reports/2026-12-12_viewer_u007_v1.md`
- 上の「未完了」の U-007 はこの追記で置き換える。`usir-main` は `5d07d97` のまま。
