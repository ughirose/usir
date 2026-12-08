# ビューア見本HTMLの更新 (2026-12-08, 記入者: Claude Code)

## 決定事項
- 再生成したのは `docs/viewer/sample_nihyakutoka_v4_foreshadowing.html` のみ。差分は指摘タブ（`#s3`）だけで、カードは 7 件から 6 件、指摘文・抜粋ラベルは 1 始まりになった。
- v1〜v3 は当時の記録として更新しない。`measure*/items.json` は 0 始まりのまま（`docs/viewer/data_conventions.md` §5）。
- テストは見本と現行出力の全体一致に変更（再生成前に失敗することを確認）。
- `scripts/` は無変更。判定ロジック・較正値・閾値の変更なし。

## 未完了
- 0 始まりの判定シートを人が画面と照合するときは 1 を足す。
- TypeScript テストは未実行（TypeScript は変更していない）。

## 次の一手
- この件で必須の作業はない。
