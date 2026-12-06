# quote_bracket 誤爆抑止 表示層案 D2 (2026-12-06, 記入者: Claude Code)

## 決定事項
- 設計調査 `2026-12-06_quote_bracket_suppression_v1.md` の案 D2 を `scripts/viewer/build_viewer.py` のみで実装（`find_multipara_quote_positions` 追加、`tier_of` で確定→候補、`GROUPS` に候補区画追加）。判定ロジック・較正値・閾値・`rejoin_closed` は無変更。降格は削除でなく候補区画（ref 維持）。
- 実測（公開コーパス216作品、Track A `/2`）: quote_bracket 確定 107 → 24。『こころ』55 → 1。真の不整合 18/18 保持。詳細は Claude-Sync の `2026-12-06_quote_bracket_d2_impl_v1.md`。
- 新規テスト `python/tests/test_viewer_multipara_quote.py`（10件）。viewer テスト 77 → 87 件、全件通過。

## 未完了
- `/3` 場面単位経路の216作品全数（調査レポートの 223→140）は未再現。
- 3場面以上跨ぎ長台詞 58件、明治期省略慣行（D4）は射程外。

## 次の一手
- 必要なら `/3` 全数での再計測。
