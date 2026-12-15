# 段D fixes8 引き継ぎ（2026-12-15）
- 報告: docs/reports/2026-12-15_stage_d_fixes8_v1.md
- 完了: usir PR 8（148ec31d）。U-016 は再測定で解消。使用記録を更新済み。
- 未解消: U-002（抽出漏れ）、U-007（人物でない候補）。
- 残り: undo/redo 後の約230〜340ms（analyzeDocument の全文再解析、plotailor/src/core/editor/CodeMirrorNarrativeExtension.ts の scheduleHistoryAnalysis）。
- 未検証: 手元の test_realtime_decoder.py の失敗（Ollama 応答が空）の原因。
