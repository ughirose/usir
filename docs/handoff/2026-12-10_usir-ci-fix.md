# usir main の CI（python）失敗の修正 (2026-12-10, 記入者: Claude Code)

## 決定事項
- 原因: CI のチェックアウトが深さ 1 のため、`answers_rejudge.py`・`pos_controls_rejudge.py` の `git log -1 -- <回答フォルダ>` が HEAD を返し、古い陽性対照の回答が全件有効に見えた。その結果 `test_real_data_status_old_answers_valid_only_where_input_unchanged` が失敗した（d058257・0b79c4e）。
- 修正 3df036d: CI の python ジョブを `fetch-depth: 0` にした。両スクリプトは浅い履歴で `ShallowHistory` を出して止まる。テストを1件追加。判定規則は無変更。
- 確認: ハーネス 1083 passed / 32 skipped。main の CI（run 48421103840）は python・ts とも success。

## 未完了
- `rejudge_inherit.py` に浅い履歴の検出は入れていない（参照は固定のコミット）。

## 次の一手
- 注釈の精度改善（可能形の否定・入学）。詳細は `2026-12-10_usir_ci_fix_v1.md`。
