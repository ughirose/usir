# ビューア常用化の仕上げ (2026-12-05, 記入者: Claude Code)

## 決定事項
- 表示側 `scripts/viewer/build_viewer.py` のみ変更。診断ロジック（`build_items.py`、判定・区分け）は不変。
  - タブ（nav）を `position:sticky` で画面上端に固定。場面ジャンプ・棚卸しリンク後の見出しは `scroll-margin-top`（nav の高さを JS で `--navh` に設定）で nav の下に出る。タブを切り替えたときだけ、nav より下にいれば nav 位置まで戻す。
  - 「候補・観察も表示する」スイッチを nav から `#s3`（自動診断の指摘）先頭へ移動。案内文を位置に依存しない文言に変更。
  - 操作部品（タブ・状態フィルタ・場面ボタン）の枠色を `#8c8273`（明: 背景比 3.44〜3.62）／`#8a8072`（暗: 4.24〜4.47）に変更。修正前は 1.29〜1.5。
  - 幅 600px 以下で状態フィルタとタブの余白を縮小。状態フィルタは幅 360 まで1行（修正前は 375 以下で2行）。幅 320 では2行のまま。
  - 伏線スレッドの抜粋: 同じ場面の2つの抜粋が重なる場合は1つに統合し、範囲内の一致語をすべて強調。`extract_scene_excerpts` の既存キーは不変で、表示用に `display` / `display_omitted` を追加。v4 で 30 字以上共有する抜粋ペアは 21 → 0。
  - ダーク配色: 色を CSS 変数に集約し `@media screen and (prefers-color-scheme:dark)` で切替。印刷は明るい配色のまま。
- 指摘カードの抜粋位置を照合（全9作品＋k2、S1 の 46 件）: 【】範囲 21 件すべて diagnose の span 本文と一致、場面番号 46 件すべて一致。不一致 0 のため修正なし。
- 参照サンプル `docs/viewer/sample_nihyakutoka_v4_foreshadowing.html` は `#s3` 以外を追従。`#s3` はテストの前提どおり旧内容のため、このサンプルにはスイッチがない（旧 `#s3` にスイッチがなく、nav からも外したため）。
- テスト追加 1 件（`test_overlapping_excerpts_are_merged_for_display`）。

## 検証
- ビューア関連10ファイル（`PYTHONUTF8=1`、システム Python、`--basetemp` を短いパスに指定）: 修正前 99 passed / 9 skipped、修正後 100 passed / 9 skipped。
  - `uv run pytest` は uv 環境に yaml がなく収集エラー。既定の basetemp は権限エラー、長いパスでは sensor_runner 系がパス長で失敗したため、`--basetemp=%TEMP%\pv` を使用。
- Chrome 158（Playwright, headless）で幅 1920/1280/390、明・暗で計測。横はみ出し 0、JS エラー 0、文字コントラスト 4.5 未満 0（明・暗）。

## 未完了
- 実機スマートフォン、Chrome 以外、印刷の用紙・PDF 出力は未確認。
- 登録人物 `tonari_b` の生 ID 表示（データ側）、k2 の見出しが ID（試験用データ）は見送り。

## 次の一手
- 実データで日常利用し、追加の不便を記録する。
