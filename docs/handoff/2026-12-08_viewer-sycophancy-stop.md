# ビューア停止（sycophancy 指摘）の修正 2026-12-08

## 決定
- 原因: `scripts/viewer/build_items.py` が、文面を持たない rule の span で `ValueError` を出していた。`build_viewer.build()` は data 配下の全作品を読むため、他作品の指摘でも停止した。
- 対象 rule: `sycophancy`、`stagnation`、`carryover_max`（nishiki `diagnose.rs` が出力する）と未知の rule。
- 扱い（ユーザー決定）: カードは出さない。指摘タブに件数と rule 名を書き、`STATS[work]["unsupported"]` / `["unsupported_refs"]` に残す。
- 判定ロジック・較正値・閾値は変更していない。

## 検証
- `python/tests/test_viewer_unsupported_rule.py`: 修正前 6件失敗、修正後 6件通過。`test_viewer_*.py` 120件通過。
- Python 全体: 変更後 12失敗/908通過/27スキップ、変更前 `0b5e34c` 12失敗/902通過/27スキップ（失敗名は同一、原因は未調査）。
- `nishiki.exe`（`5802e8a`）の合成文出力（sycophancy 3件）で生成を確認。公開データ 10作品は変更前後で HTML と STATS（追加キー以外）が一致。
- `python scripts/harness.py test`: 終了コード1（収集エラー11件）。

## 未完了
- 公開216作品での再実測は未実施（本文が `usir` / `usir-phase15` にしかなく、読まない指定）。
- `pyyaml` が `pyproject.toml` の依存に無い。
