# usir レイテンシテスト修正 (2026-12-18, 記入者: Claude Code)

## 決定事項
- `benchmarkInstrumentationLatency` を、全体平均からバッチ平均の最小値に変更（`wasmLoader.ts`、`bestOfBatchesMean`）。閾値 1.0 ms / 10 us は不変。
- 詳細: `docs/reports/2026-12-18_usir_latency_fix_v1.md`

## 未完了
- 依頼時点の赤をテストとしては再現できていない（負荷下のベンチ関数での超過のみ再現）。同じ赤が再発したら、失敗時の実測値（instrumentation / kernel）を保存して確認する。
- 新規 worktree は `usir-core` ビルドと `python` の `uv sync` が必要。

## 次の一手
- 再発時、`USIR_SKIP_LATENCY` を使わず、負荷条件と実測値を記録する。
