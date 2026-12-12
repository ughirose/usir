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
