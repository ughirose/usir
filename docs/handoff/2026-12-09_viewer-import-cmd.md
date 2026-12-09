# ビューア取り込みコマンド (2026-12-09, 記入者: Claude Code)

## 決定事項
- `viewer_cli.py import <本文> --data-root <root> [--work] [--nishiki] [--encoding] [--force] [--serve]` を追加。手作業4手順と出力がバイト一致（公開3作品）。
- nishiki の探索は `--nishiki` → `NISHIKI_BIN` → PATH。`nishiki.diagnose/3` 以外は拒否。一時フォルダで作りページ生成を確認してから移す。台帳 `characters.yaml` は書かない。
- テスト `python/tests/test_viewer_import.py`（23件＋実バイナリ1件、`NISHIKI_BIN` 指定時）。判定ロジック・`build_viewer.py` は無変更。

## 未完了
- 取り込み作品の見出しは作品ID のまま。場面注釈なし。ダーク配色の印のコントラスト。実機スマホ・非 Chromium・印刷・非 Windows でのテスト未確認。

## 次の一手
- 印の色を直すか、題名オプションを作るかを決める。詳細は `2026-12-09_viewer_import_cmd_v1.md`。
