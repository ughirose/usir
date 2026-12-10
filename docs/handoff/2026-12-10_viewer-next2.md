# viewer next2 引き継ぎ（2026-12-10、使用量上限で中断）

## 状態
- ブランチ feat/viewer-annotation5（ワークツリー C:/dev/usir-viewer-annotation5）。main には未取り込み。
- コミット: b31d8f0 v6（再現率改善）、25ff031 v7、本コミット（テスト test_viewer_annotation7.py、本メモ）。
- 内蔵9作品の出力は v6・v7 とも基準とバイト一致（ann3/build_all.py）。test_viewer_annotation*.py は 138 passed。
- ハーネス全体（python scripts/harness.py test）は未実行。

## 実測（scratchpad: C:/Users/user/AppData/Local/Temp/claude/s/264745828050/scratchpad/ann6, ann7, ann8）
- 再現率（場面を伏せて正解の移動を付けた。場面と場所で照合）
  - ann6（24場面、v5 の調査用）: v5 2/14。
  - ann7（8作品32場面）: v5 7/28、v6 8/28（v6 のホールドアウト）。v7 17/28 は v7 の設計に使ったため開発値。
  - ann8（未使用8作品24場面、v7 のホールドアウト）: v5 6/23、v7 10/23。正解は伏せた状態で22件付け、後から「人事課へ行って」の1件を追加した（事後の修正、gold_blind.json が修正前）。
- 精度（ann8）
  - サンプル内: v5 6/11、v7 10/15。
  - v5→v7 の差分（8作品全体）: 追加19件のうち正15・誤4（京を離れて〔主語が兵乱〕、兵火をくぐって〔比喩〕、水中を潜りぬけ、他処から来た手紙）。削除4件はすべて「戦争に行く」で、移動自体は実際だが「戦争」は場所ではない。
  - v6 の開発用42作品への追加221件は目視確認のみで、正式な正誤付けはしていない。
- 残る見落とし（ann8 の v7）: 引用内の移動5件（v2 から仕様で除外）、助詞と動詞の間に語が入るもの（ツカツカと入って・御座を移され・引っぱって来る）、から＋語＋動詞、ひらがな動詞（おりて）、「外へ出た」（単漢字の 外 が NOT_PLACE）、「二階を降りた」（を＋降りる が離脱動詞にない）。

## NEXT
1. docs/viewer/data_conventions.md §6 に v6・v7 の行を追加する。
2. コミット後にハーネスを実行し、origin/main を fetch して fast-forward で取り込み、CI の緑を確認する。
3. レポート docs/handoff/2026-12-10_viewer_next2_v1.md を書き、Claude-Sync/inbox へコピーする。
