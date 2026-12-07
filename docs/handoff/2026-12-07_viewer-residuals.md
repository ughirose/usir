# ビューア残件修正: 日本語化・内部 id 表示・公開テキスト確認 (2026-12-07, 記入者: Claude Code)

## 決定事項
- 表示のみ変更。判定ロジック・較正値・閾値・`build_items.py` は無変更。
- 台帳読み込みの注意文を日本語化（`dryrun_impact.py`）。影響試算タブは名称表示、id は title（`viewer_dryrun.py`）。
- 名前の無い人物は「名称未登録の人物」、指摘参照 `sasae#N` と括弧の診断コードは本文に出さない（`build_viewer.py`）。
- 見本 `docs/viewer/sample_nihyakutoka_v4_foreshadowing.html` の `tonari_b` 該当箇所を更新。
- 『こころ』（青空文庫、SHA-256 は manifest と一致）で確定 1 件・D2 候補 54 件を表示確認。

## 未完了
- 述語コード（`MOVED_TO` 等）、`[emotion]` 等の区分、出来事・気分コードは英字のまま。
- 指摘文の場面番号が 0 始まり（カード見出しは 1 始まり）。`build_items.py` 側。
- `diagnose/2` 出力は `span_candidates` が無く、そのままではビューアを生成できない。
- テストは `uv run --with pyyaml` と `PYTHONUTF8=1` が必要。

## 次の一手
- 場面番号の 0/1 始まりの扱いを決める。
