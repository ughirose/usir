# 移動候補の重複除去 v16 (2026-12-11, 記入者: Claude Code)

## 決定事項
- ブランチ `feat/viewer-dedup-v1`（`origin/main` 76f2e4c から）。コードは `6d781ae`。
- 7件以上の場面でだけ、他の候補が内容を含むものを落とす（`scripts/viewer/annotation_suggest.py` の `_drop_redundant`）。
- 結果と数値は `docs/reports/2026-12-11_viewer_dedup_v1.md`。未使用144作品で出力はv15と同一（効果なし）。

## 未完了
- main へ取り込むかはユーザー判断（推奨は取り込まない）。PRは作っていない。
- `test_cli_title_option` は既定の文字コードで失敗する（変更前から）。`PYTHONUTF8=1` なら通る。
- `C:/dev/nishiki` の現行ビルドには `diagnose` が無い。取り込みには `NISHIKI_BIN=C:/dev/nishiki-mainint/target/release/nishiki.exe` を使った。
- 使用済みに追加: 雲南守備兵、淪落、死のなかの風景、雁坂越。

## 次の一手
- 超過場面の誤候補（意図・地理の説明）を除く案を検討する。重複の規則を広げる場合は、別の未使用作品で評価する。
