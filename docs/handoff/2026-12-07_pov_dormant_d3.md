# pov_contamination 休眠化 表示層案 D3 (2026-12-07, 記入者: Claude Code)

## 決定事項
- `scripts/viewer/build_viewer.py` で pov_contamination を既定非表示（tier `pov_suppressed`）。件数と ref は `STATS[work]["pov_suppressed"]` / `["pov_suppressed_refs"]`。判定ロジック・較正値・閾値・arbitration.py・build_items.py は無変更。
- 再表示は `--show-pov-candidates`（build_viewer.py、viewer_cli.py の build / serve）。オプトイン時の HTML は変更前とバイト一致（11/11）。
- 公開10作品: pov 表示 27→0、候補 45→18、カード 38→15。
- テスト: viewer 87→93 全通過。python 全体 875→881 passed、失敗 12 件は変更前後で同一。

## 未完了
- 判定層（fid.rs ほか）の修正と再実測。それまで K2 型の検出も既定では表示されない。
- 既存の失敗 12 件（本変更とは別）。PyYAML が python/pyproject.toml に無く、`uv run --with pyyaml pytest` が必要。

## 次の一手
- 判定層の凍結解除時に R1（fid.rs 局所修正）→ 再実測 → `tier_of` の分岐を外す。
