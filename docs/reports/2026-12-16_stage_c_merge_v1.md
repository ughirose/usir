# 段C main 合流（2026-12-16, v1）

## 結論
段C（AI 判定の陽性対照）の測定ブランチ `docs/stage-c-positive-control`（9bb6b40、1 commit）を usir main へ合流した。PR は ughirose/usir#16（ブランチ `docs/stage-c-merge-1216`、マージコミット方式、main のマージコミット d1543b8）。`git merge-base --is-ancestor 9bb6b40 origin/main` で合流を確認した。測定値・結論は変更していない。

## 合流したもの（origin/main a20c489 との差分、9ファイル）
- `docs/reports/2026-12-11_stage_c_positive_control_v1.md`（段C レポート本体）
- `docs/reports/2026-12-11_ai_judging_75_v1.md`（冒頭に「検出率 0.90 の判定者による暫定判定」の注記）
- `docs/reports/2026-12-11_roadmap_v3.md`（段C の状態を「完了」、結果を記載、課題欄の更新）
- `docs/handoff/HANDOFF.md`（段C 行と合流記録行）
- `scripts/viewer/build_stage_c_controls.py`、`scripts/viewer/stage_c/` の4ファイル（answers・key・result の json、sheet の md）

段C の測定値（レポート本体の再掲）: 合成した矛盾30問の検出 27/30（0.90、Wilson 95%区間 0.74〜0.97）、原文45問は real 0件。

## 合流時の衝突と処理
1. `docs/handoff/HANDOFF.md` 末尾（内容の衝突）: main 側の「2026-12-11 viewer v19 取込」行とブランチ側の「2026-12-11 段C 陽性対照」行が同じ位置に追加されていた。両行を日付順に残し、「2026-12-16 段C main 合流」の行を追加した。段C 行の「（main 未合流）」は 12-11 時点の記録として残した。
2. `docs/reports/2026-12-11_roadmap_v3.md` の変更履歴（git 上は自動マージ、内容は重複）: main とブランチがそれぞれ別内容の「v3.1」を追加していた（main: 段B 基準値の変更、ブランチ: 段C 結果の反映）。段C の項を v3.2 に繰り下げ、main の v3.1 の後ろへ移した。繰り下げた理由は項の中に記載した。

## 検証（ローカル、ワークツリー `C:\dev\usir-stage-c-merge`）
- `python scripts/harness.py test:py`: 1324 passed、32 skipped、6 warnings（numpy の RuntimeWarning）、247 秒、終了コード 0。追跡ファイルの書き換えは無し（`git status` で確認）。
- `python -m py_compile scripts/viewer/build_stage_c_controls.py`: 成功。
- `scripts/viewer/stage_c/*.json` 3件: `json.load` で parse 成功。
- TS テスト（`pnpm test`）: 未実行。TS のファイルに変更が無いため。
- `build_stage_c_controls.py` の再実行による出力の再現: 未実行。

## CI
- `ci.yml` は main への push と手動実行のみで、PR では走らない。
- マージ後の main の CI（マージコミット d1543b8）は success（約1.5分後に `gh run list` で1回確認）。直前の main の実行（a20c489）も success で、v1 初稿に書いた「課金停止で失敗が見込まれる」は誤りだったため訂正した。CI の監視タスクは置いていない。
- この訂正の PR のマージで main の CI がもう1回走る（docs のみの変更でも ci.yml に paths の除外が無いため）。

## 未検証のまま残る事項（段C レポートから変化なし）
- 自然に起きる矛盾に対する検出力。
- 同じ問題の再判定の一致率。

## 残り
- 元ブランチ `docs/stage-c-positive-control` は削除していない。
- gold の held-out 25作への拡大（v9 状態レポート 6.3）は別ブランチで、本合流の対象外。
