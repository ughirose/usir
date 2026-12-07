# ビューア実ブラウザ目視確認: 編集・影響試算・D2表示 (2026-12-07, 記入者: Claude Code)

## 決定事項
- 指示: Claude-Sync/inbox `2026-12-07_viewer_visual_check_pack_v1.md`。ワークツリー `C:\dev\usir-viewer-check`。
- 表示側のみ3点を修正（判定ロジックは無変更）:
  - `viewer_dryrun.py`: 390px で対象項目 select が 97px はみ出す。
  - `viewer_dryrun.py`: 600px 以下で波及項目の表の列が1〜2文字幅になる → 横スクロール表示。
  - `viewer_editor.py`: 保存エラー／保存完了の文言が画面外になる → 文言の位置へスクロール。
- テスト（test_viewer_*.py, test_ledger_structure.py, test_dryrun_*.py, test_sensor_runner*.py、`PYTHONUTF8=1`）: 187 passed, 9 skipped。

## 未完了
- 収録9作品は確定0件・D2降格0件。確定カードとD2候補区画は自作の合成テキストでのみ表示確認。
- 除外 dependsOn の注意文が英語（`dryrun_impact` 側の出力）。場面一覧の登場人物に内部id `tonari_b` が出る（データ側）。
- 実機スマートフォン、Chromium 系以外、印刷は未確認。

## 次の一手
- 上記の英語文言と `tonari_b` を直すかを Yuji さんが決める。
