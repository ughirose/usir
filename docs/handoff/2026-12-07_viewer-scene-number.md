# ビューア指摘文の場面番号1ずれ修正 (2026-12-07, 記入者: Claude Code)

## 決定事項
- 原因は表示側。データの `scene` は 0 始まり、画面は 1 始まりで、`build_items.py` の指摘文・抜粋ラベルが 0 始まりのまま画面に出ていた。
- `build_items.build(scene_base=0)` を追加し、ビューアだけ 1 を渡す。計測用の既定出力は 0 始まりのまま（変更前と完全一致を確認）。
- テスト: `python/tests/test_viewer_scene_number.py`。修正前 58 件の不一致、修正後は通過。
- Python 全体（PYTHONUTF8=1, --basetemp 指定）: 7 failed / 891 passed / 27 skipped。失敗 7 件は修正前と同名。原因は未調査。

## 未完了
- `measure*/items.json` と、そこから作る判定シートは 0 始まりのまま。画面の番号と照合するときは 1 を足す。
- TypeScript テストは未実行（TypeScript は変更していない）。

## 次の一手
- この件で必須の作業はない。
