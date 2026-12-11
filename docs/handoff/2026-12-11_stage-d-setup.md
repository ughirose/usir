# ロードマップ v3 段D の土台 (2026-12-11, 記入者: Claude Code)

## 決定事項
- 使用記録は `Claude-Sync/relay/USAGE_NOTES.md`。Relay が読む（relay commit 97f36fd、remote なし）。
- 測定は `scripts/viewer/measure_annotations.py`、手順は `docs/viewer/annotation_measure_v1.md`。
- 詳細: `docs/reports/2026-12-11_stage_d_setup_v1.md`

## 未完了
- 確定注釈は0件。適合率・再現率は未算出。
- 使用記録からの実際の起票は未確認。

## 次の一手
- 手順書の1〜3で公開テキスト3作品を取り込み、確定する（Yuji）。
- Antigravity 再開後の初回起票（12-13 13:40 の確認）で、指示文に使用記録の節が入るかを項目がある状態で確かめる。

## 追記: 手順の試行（2026-12-11）
- AI暫定の注釈（人手の正解ではない。較正に使わない）で1作品（000879_000103）の取り込みから測定まで通した。終了コード0。
- 詳細: `docs/reports/2026-12-11_stage_d_trial_v1.md`（ブランチ `docs/stage-d-trial`）。
- 完了条件（作者の確定注釈3作品、解消3件）は未達のまま。編集タブからの確定は未検証。
