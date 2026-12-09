# usir main の CI（python）失敗の修正 v1（2026-12-10, 記入者: Claude Code）

## 1. 結論
- 原因: CI のチェックアウトが浅い履歴（深さ 1）だったため、`answers_rejudge.py` と `pos_controls_rejudge.py` の「古い回答がどの入力に対するものか」の判定を誤った。
  - 両スクリプトは、回答フォルダを最後に変えたコミットを `git log -1 -- <回答フォルダ>` で求める。そのコミット時点の判定バッチと今のバッチを比べる。
  - 深さ 1 の clone では、このコマンドが浅い先端（HEAD）を返す。HEAD のバッチは今のバッチなので、古い回答がすべて「今の入力に対する回答」に見える。
  - その結果、`test_viewer_pos_controls_rejudge.py::test_real_data_status_old_answers_valid_only_where_input_unchanged` が失敗した。期待は P03〜P05 が pending、CI の結果は全件 valid。
  - 手元（全履歴あり）では通っていたため、気付かなかった。
- 修正（3df036d）:
  1. CI の python ジョブを `fetch-depth: 0`（全履歴）でチェックアウトする。
  2. 両スクリプトは、浅い履歴を検出したら `ShallowHistory` で止まるようにした。誤った状態を黙って返さない。
  3. 浅い履歴で止まることを確かめるテストを1件追加した。
- 較正値・閾値・判定ロジックは変更していない。回答の有効・保留の規則（入力の SHA-256 の一致）もそのまま。
- 確認:

  | 確認 | 結果 |
  |---|---|
  | 修正前 0b79c4e、手元の深さ 1 の clone | 1 failed（CI と同じ） |
  | 同、全履歴 | 10 passed |
  | 修正後、深さ 1 の clone | `ShallowHistory` で明示的に失敗（誤った状態は返さない） |
  | 修正後、全履歴 | 関連テスト 18 passed |
  | CI ブランチ `ci/fix-pos-controls-shallow`（run 48420288892） | ts・python とも success |
  | 手元のハーネス（3df036d） | 1083 passed / 32 skipped（exit 0） |
  | main の CI（3df036d、run 48421103840） | python・ts とも success |

## 2. 経緯
- 失敗した main の CI:
  - run 48315015251（d058257、2026-12-09 13:41 UTC、日本時間 22:41）
  - run 48419028475（0b79c4e、2026-12-09 22:19 UTC）
- どちらも python ジョブだけが失敗し、失敗したのは上記の1件（1 failed, 1045 passed）。ts ジョブは成功。
- 直前の成功は 028e246（run 48313609587）。間に入った 571ac16「rebuild positive controls on current items」で、P03〜P05 の入力が変わった。そこで、古い回答の判定が履歴に依存するようになった。

## 3. 限界・未確認
- `rejudge_inherit.py` も `git ls-tree` で過去のコミットを読む。ただし参照は固定のコミットなので、`fetch-depth: 0` の下では同じ問題は起きない。浅い履歴の検出は入れていない。
- CI は全履歴を取るため、チェックアウトが数秒長くなる（実測していない）。

## 4. NEXT
- 注釈の精度改善を続ける（可能形の否定・入学。`2026-12-09_viewer_annotation3_v1.md` §7）。
