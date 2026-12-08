# pyyaml 依存追加と pytest 失敗の切り分け（2026-12-08）

## 決定・変更
- `python/pyproject.toml` に `pyyaml>=6.0` を追加。`python/uv.lock` は pyyaml 6.0.4 の追加のみ。
- `--with pyyaml` は不要になった。判定ロジック・較正値・閾値は変更していない。

## 実測（Windows、CPython 3.14、基点 `00bfd41`、新規ワークツリー）
| 条件 | 結果 |
|---|---|
| 変更前 `uv run pytest` | 収集エラー11件（`No module named 'yaml'`）で中断 |
| 変更前 `PYTHONUTF8=1` + `--with pyyaml` | 7 failed / 913 passed / 27 skipped |
| 変更後 `PYTHONUTF8=1 uv run pytest` | 7 failed / 913 passed / 27 skipped（失敗名は同一） |
| 変更後 `uv run pytest` | 12 failed / 908 passed / 27 skipped |
| 変更後 `python scripts/harness.py test` | 終了コード1（12 failed）。Vitest は node_modules が無くスキップ |

## 残る失敗の原因
- 5件（`test_dryrun_adopt` 1、`test_dryrun_impact` 2、`test_ledger_structure` 2）: Windows の cp932。`PYTHONUTF8=1` で通る。
- 3件（`test_step1_sensor_eval`）: `python/usir_py/sensor_eval/run_step1_f9.py:715` の help 内の `%` が未エスケープ。3.14 の argparse が `ValueError: badly formed help string` を出す。3.13.16 では同ファイル28件すべて通過。
- 2件（`test_phase_d_usir_forge`）: `packages/usir-core/dist/index.js` が無い（TS 未ビルド）。ビルド後に通るかは未確認。
- 2件（`tests/v5`）: git 管理外の `data/aozora_cache/` が無い。取得後に通るかは未確認。

## 未完了
- 上記12件の修正（今回の範囲外）。
