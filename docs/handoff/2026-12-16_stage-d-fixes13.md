# 段D使用記録 U-032・U-007・U-002 (2026-12-16, 記入者: Claude Code)

## 決定事項
- 報告: docs/reports/2026-12-16_stage_d_fixes13_v1.md（usir・worldcraft・Drive inbox に同じ内容）
- U-032（U-031 の残り）: worldcraft PR 985。`plotailor/src/core/editor/CodeMirrorNarrativeExtension.ts` の `runHistoryAnalysis` で、undo/redo の解析結果の反映を次のタスク、右ペインへの通知を描画の後に分けた。使用記録 `[x]`。基準の条件では修正前も0で区別できず、CPU 2倍制限の補助測定で undo 60〜93→0ms。
- U-007: usir PR 15。場面注釈に人物の候補のまとめて却下を追加（`viewer_editor.py` の anCandRow / anPickGroup / anRejectPicked）。操作回数 120→58。候補の誤りは残るため `[ ]`。
- U-002: usir PR 15。`annotation_suggest.place_words` の語尾に 場・室・堀・沼、上限20。評価114件で一覧から1回の回収 19→22。抽出漏れは残るため `[ ]`。

## 未完了
- CI 未実行。判定は Claude 1人。
- U-032: CPU 制限下の redo に長い処理が 3/20 回（57〜66ms）残る。原因未調査。
- usir の既存の失敗2件（test_cli_title_option の cp932、test_realtime_decoder の Ollama 空応答）は未対応。
- 測定スクリプト（redo_bench 系、u002_manual.py、u007_ops.py、u007_ui.cjs）は作業フォルダ C:/Users/user/AppData/Local/Temp/claude/s/334131245675/scratchpad にあり、リポジトリには入れていない。正解ファイルは C:/Users/user/AppData/Local/Temp/claude/s/582644963674/scratchpad（u002/gold.tsv、u007e/labels.tsv）と …/204932861396/scratchpad/ev20/gold.json。

## 次の一手
- U-032: CPU 2倍制限で redo の長い処理をトレースし、描画フレームの内訳を見る。
- U-007・U-002: 実際の作品で使い、残る手間を使用記録に書く。
