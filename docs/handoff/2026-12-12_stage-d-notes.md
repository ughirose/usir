# 段D 使用記録の初回記入 (2026-12-12, 記入者: Claude Code)

## 決定事項
- `Claude-Sync/relay/USAGE_NOTES.md` に U-001〜U-003 を記入した。次の番号は U-004。
- 利用者の決定: 3件とも行内に「main へ直接入れず PR か DECISION で止める」と書く。
- 詳細: `docs/reports/2026-12-12_stage_d_notes_v1.md`

## 未完了
- 本番の planner の読み込みと起票は未確認（Antigravity は 2026-12-13 11:31 JST まで使用不可）。
- 停止条件は relay のコードでは強制されない。
- relay の `plan()` の「直近のレポート」に日付付きレポートが入らない（`sort().slice(-8)`）。未修正。
- 実測由来の3件を段Dの解消件数に数えるかは未決定。

## 次の一手
- 2026-12-13 の起票後、`Claude-Sync/relay/queue/`・`proposed/` で `[U-001]`〜`[U-003]` の扱いを確認する。
