# 段D使用記録 U-002・U-007 fixes15 (2026-12-16, 記入者: Claude Code)

## 決定事項
- 報告: docs/reports/2026-12-16_stage_d_fixes15_v1.md（usir・Drive inbox に同じ内容）
- U-002: 移動の言い回しの前の語の一覧（`annotation_suggest.py` の `placeDropped`・`LOOSE_MOVE`）を評価。段2 21→13回は満たしたが、増えた語の正解 12.3%（基準 20%）で取り込まず。f7fbbf3 を 4c68b83 で revert。
- U-007: 「残りの候補をすべて選ぶ」を操作回数の模型で評価。u007b 139作品で 211→126（59.7%、基準 50%以下）で未実装。
- 使用記録は2件とも `[ ]` のまま結果を追記。

## 未完了
- CI 未実行。判定は Claude 1人。
- U-002 の評価データ（fixes12 の超過16場面）は2回使用済み。次は新しい評価データが要る。
- 測定スクリプト（u002_m15.py、u007g_ops.py、ctx.py）は C:/Users/user/AppData/Local/Temp/claude/s/541439202283/scratchpad にあり、リポジトリには入れていない。u007b の本文は …/s/882397601954/scratchpad/um/root、正解は …/s/856446062241/scratchpad/u007b/gold.tsv。

## 次の一手
- U-007・U-002 を閉じるか続けるかをユーザーが決める（報告の 7.）。
