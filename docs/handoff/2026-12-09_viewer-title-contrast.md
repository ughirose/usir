# ビューア 題名オプションと印のコントラスト (2026-12-09, 記入者: Claude Code)

## 決定事項
- `viewer_cli.py import --title <題名>` を追加。`<作品フォルダ>/title.txt` に保存し、見出しは title.txt → `build_viewer.TITLES` → 作品ID の順で決める（`build_viewer.read_title`）。空・制御文字・101字以上は拒否。`--force` で `--title` なしなら既存の題名を残す。
- ダーク配色の印 `--mark` を `#6b5a1a` → `#d9b54a`、印の文字色 `--mark-fg` `#1c1a17` を追加（`mark` と `.dr-hit`）。抜粋背景との比 2.43 → 8.35、文字 5.25 → 8.81。ライトは無変更。
- テスト `python/tests/test_viewer_title_contrast.py`（18件）。見本 v4 は CSS 3行のみ更新。判定ロジック・STATS は無変更（9作品で一致を確認）。

## 未完了
- 伏線スレッドのキーワード印 `mark.kw`（ダークで背景との比 1.95）は未変更。
- 実機スマホ・非 Chromium・印刷・非 Windows は未確認。

## 次の一手
- `mark.kw` のダーク配色を同じ方式で直すかを決める。詳細は `2026-12-09_viewer_title_contrast_v1.md`。
