# 場面跨ぎ長引用の候補降格 B2-5 (2026-12-08, 記入者: Claude Code)

## 決定事項
- 表示層のみ。`build_viewer.py` に `long_quote_across_scenes` を追加。対応括弧が 2〜5 場面先で、間に同種括弧が 0 個の quote_bracket を確定から候補へ降格する（ref は維持）。判定ロジック・較正値・閾値・`rejoin_closed`・D2 は無変更。
- テスト: `python/tests/test_viewer_scene_span_quote.py`。`test_viewer_*.py` は 114 件通過（`uv run --with pyyaml`。pyyaml は pyproject の依存に無い）。
- 公開 216 作品（nishiki `5802e8a`、build() 出力で比較）: 確定 140→82（31→19 作品）、確定→候補 58、他の遷移 0、真の不整合 18/18 が確定、注釈付き 10 作品の差分 0。
- 合成誤植（前回スクリプト、種 20261207）: 単発 50/50 確定。場面差 2 以上は確定 96/100、候補 4、非表示 0。

## 未完了
- 中間に同種括弧が無い複合誤植は候補へ降格する（上の 4/100）。
- 既存の不具合（未修正）: `build_items.build` は `sycophancy` の指摘で `ValueError` になる。216 作品の場面単位経路では 15 作品が該当。上の測定は quote_bracket の指摘だけを渡して行った。

## 次の一手
- `sycophancy` の指摘をビューアでどう扱うかを決める。
