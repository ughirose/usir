# ビューア実ブラウザ目視確認 (2026-12-05, 記入者: Claude Code)

## 決定事項
- 閲覧画面は `scripts/viewer/build_viewer.py`。実Chrome 158 で幅 1920 / 1280 / 390 を確認し、表示側のみ3点を修正。
  - 薄い文字色（.meta / .ev / footer、コントラスト 2.75〜3.9）を `#6c6358` に変更。
  - 幅 600px 以下で棚卸し表の列が1〜2文字幅になるため、項目ごとの縦積み表示に変更。
  - `jumpScene` / `openFs` が長い項目で見出しを画面外にするため、スクロール位置を中央から先頭に変更。
- 参照サンプル `docs/viewer/sample_nihyakutoka_v4_foreshadowing.html` は CSS/JS の行のみ更新（タブ3はテストの前提どおり旧内容を保持）。
- テスト（ビューア関連10ファイル、`PYTHONUTF8=1`）: 99 passed, 9 skipped（nishiki バイナリ無し）。

## 未完了
- 印刷の実出力（用紙・PDF）は未確認。実機スマートフォン、Chrome 以外のブラウザは未確認。
- `PYTHONUTF8=1` なしでは `test_dryrun_impact.py` の2件が cp932 の符号化エラーで失敗（修正前の main でも同じ）。
- タブはスクロールに追従しない、ダーク配色なし（所見のみ）。

## 次の一手
- 所見のうち対応するものを Yuji さんが選ぶ。
