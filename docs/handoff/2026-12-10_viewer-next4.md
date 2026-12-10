# 2026-12-10 viewer next3/next4 引き継ぎ（移動候補 v8〜v10）

## 決定・事実
- `scripts/viewer/annotation_suggest.py` の VERSION は annotation_suggest.v10。版ごとのコミットは v8 2996ad8、v9 4b17111、v10 2626c20、規約 e7ae8ca。いずれも main に取り込み済みで、CI は success。
- バージョンのテストは、数値で比較する形（`int(VERSION.rsplit(".v",1)[1]) >= N`）に変えた。v10 になると文字列比較では "v10" < "v9" となり、テストが失敗したため。
- 未使用作品での再現率は、v9 が ann10 で 7/21 → 10/21、v10 が ann11 で 6/19 → 9/19。詳細はレポート `2026-12-10_viewer_next4_v1.md`。
- 組み込み9作品の生成物は v5 とバイト一致。ハーネスは 1176 passed、32 skipped。

## 未完了・次の一手
- 問いかけ・仮定・否定の移動を外す。例: 「行ってごらんなされましたか」「出てまた報ゆるの時なき」「駆けつける用意ではあるまい」「離れたくない」。
- 場面ごとの上限 `MAX_MOVES_PER_SCENE=6`（annotation_suggest.py:124、切り捨ては :567）で正しい移動を2件落とした（黒白 33場面の安洋食店、誘拐者 の店頭）。上限の値は変えずに、残す候補の選び方を検討する。
- 評価用の正解・差分はスクラッチ（ann7〜ann11）にあり、セッションが変わると消える可能性がある。
- 古いリモートブランチ feat/viewer-annotation5 は rebase 前のまま。force push の許可が出ない限り触らない。作業ブランチは feat/viewer-annotation5-r1。
