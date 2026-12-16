# 段D使用記録 U-031・U-007・U-002 (2026-12-16, 記入者: Claude Code)

## 決定事項
- 報告: docs/reports/2026-12-16_stage_d_fixes12_v1.md（worldcraft にも同じ内容）
- U-031（U-030 の残り）: worldcraft PR 978。undo/redo 後の多層装飾を遅延実行にし、縦 redo の keydown 処理 49〜50→23ms。使用記録 `[x]`。
- U-007: 規則 v25（v24＋作品の引用・複数・人数）は新150作品で基準1（78.4%）・5（14→11、21%減）未達。取り込まず v22 に戻した。評価データは使用済み（docs/viewer/eval_used_works_u007e.md）。
- U-002: 規則 v26（通過・出発・乗車の型）は超過16場面（正解114件）で一致 69→69、基準1・2未達。取り込まず v22 に戻した。

## 未完了
- U-007・U-002 は未解消。U-031 の1回目の undo の 68〜75ms は原因未調査。
- CI 未実行。判定は Claude 1人。正解ファイル（u007e/labels.tsv、u002/gold.tsv）は作業フォルダ C:/Users/user/AppData/Local/Temp/claude/s/582644963674/scratchpad にあり、リポジトリには入れていない。
- 既存の失敗 test_viewer_title_contrast::test_cli_title_option（cp932）は未対応。

## 次の一手
- U-002: 画面側の手動回収（PR 8・10）の回収率を今回の正解114件で測る。
- U-007: 印を一括で外す操作の手間を測るか、基準（80%）を見直すかを決める。
