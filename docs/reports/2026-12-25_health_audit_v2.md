# 健全性監査 残存18件の上位5項目の解消 v2（2026-12-25）

Plane: DEV-106。前回は `2026-12-24_health_audit_v1.md`（DEV-115、残存 18 件）。作業は 2026-12-25 00:20〜00:45 JST 頃、Lattice ローカル。GitHub Actions は不使用。

## 1. 結論

- 残存 18 件は **解消 14、部分解消 1、残存 3** になった。
- 対象は v1 §5 の推奨順の 5 項目（決定台帳、nishiki `49eabda`、OPEN_DECISIONS、Plane、worktree）。「上位5件」に番号の定義がなかったため、この範囲は利用者が 2026-12-25 に確認した。
- 前回までの監査の記述に誤りを 2 件見つけた（§4）。
- コードと本番設定は変更していない。このためテストは実行していない。

## 2. 18 件の現況

番号は v1 §2 のもの。

| # | 項目 | 現況 | 根拠 |
|---|---|---|---|
| 1〜8 | DEC-161〜168 の追補 | 解消（8件） | `08_DECISION_LEDGER.md` の末尾に追記。1517 → 1598 行 |
| 9 | nishiki `49eabda` | 解消 | 1回限りの例外として残す（利用者の決定）。DEC-169 に記録。変更禁止の規則は維持 |
| 10 | OPEN_DECISIONS の滞留 | 解消 | 9 行を `[x]` にした。未決 26 → 17 |
| 15 | worktree 10 件と孤立フォルダ | 部分解消 | 7 件と `usir-qe-guard-v1` を削除、3 件は残した（§3） |
| 16 | Open PR 7 件 | 残存 | 対象外。同じ 7 件（worldcraft #1086 #967 #961 #957 #945、relay #6 #4） |
| 17 | DEV-83 | 解消 | Done（DEV-78・DEV-107 で完了済み） |
| 20 | DEV-77 | 解消 | Done。**実 IME の確認は未実施のまま** DEV-103 へ移管 |
| 21 | DEV-36/37 | 解消 | Cancelled。確認範囲を DEV-93 に統合 |
| 22 | DEV-38 | 残存 | 完了の根拠がなかったため変更していない（§4） |
| 23 | DEV-23（`C:\dev` 整理） | 残存 | #15 の 3 件が残るため |
| 24 | DEV-30 | 解消 | In Progress |

## 3. worktree の整理

| 対象 | 結果 | 退避したデータ |
|---|---|---|
| `usir-viewer-cap-order` | 削除 | `data/aozora_eval21` 800 ファイル |
| `usir-viewer-habitual` | 削除 | `data/aozora_eval18` 280 |
| `usir-viewer-recall` | 削除 | `data/aozora_eval19` 200 |
| `usir-viewer-recall2` | 削除 | `data/aozora_eval20` 240 |
| `usir-viewer-u007b` | 削除 | `data/aozora_eval_u007b` 150 |
| `worldcraft-ledger-dict-backflow3` | 削除 | `.work` 54 |
| `worldcraft-specialized-exp2` | 削除 | `.m2-out`・`.cache`・実験ログ 60 |
| `usir-phase15` | 残した | main を checkout 中。`e_run/local_run2.log` が未追跡 |
| `nishiki-p4dprep` | 残した | 採点ファイルが未追跡で、扱いは OPEN_DECISIONS L11 の判断待ち |
| Temp の `base` | 残した | 追跡ファイル 1447 件が削除された状態。他セッションの一時領域 |

- 退避先は `C:\dev\_branch_backup_2026-12-25`（約 1.3 GB）。1,784 ファイルすべてで SHA-256 が一致した。
- `.venv`、`node_modules`、キャッシュは退避せずに消した。`specialized-exp2` の `.venv-m2`（5.1 GB）は、パッケージ名と版の一覧だけを残した。
- ブランチは消していない。全コミットが push 済みである。
- worldcraft の 2 件は submodule を理由に通常の削除が拒否された。本体と submodule に未コミット・未 push・stash がなく、ローカルのタグ 14 件が origin と一致することを確認してから `--force` を使った。

## 4. 前回までの監査の誤り

1. **DEV-38 は DEV-69 で完了していない。** `final_audit_v1` と `health_audit_v1` は完了済みとしたが、DEV-69 が隔離したのは relay の人待ちタスク 19 件と OPEN_DECISIONS の行で、CI のテスト隔離ではない。DEV-69 の時点で失敗するテストは見つかっていないため、CI 復旧（DEV-93）の後に要否を判断する。
2. **OPEN_DECISIONS L38（段B の判定）は失効ではなく解決済み。** 12/20 に「基準を満たす」で確定している（`2026-12-20_relay_latency_resume_v1.md`、DEV-29）。`2026-12-21_progress_memo_v1.md` は未決と書いており、記録が食い違う。CI の赤 4 件の読み替えを採ったかは、記録では確認できない。

## 5. 残作業

| 優先 | 作業 | 期限・担当 |
|---|---|---|
| P0 | DEV-3 Jules エクスポートの次手を決めて退避 | **2026-12-31**、本人の判断 |
| P1 | antigravity の再ログイン（v1 §3-4。今回は再確認していない） | 本人 |
| P1 | `contract_paths` の根拠の追認（DEC-167 に未確認と記録） | 本人の判断 |
| P1 | DEV-93 CI 復旧と、usir の `ci: true` への復帰 | 2027-01-02 以降 |
| P2 | Open PR 7 件（うち 4 件は DEV-22） | 1月 |
| P2 | 残した worktree 3 件（DEV-23）、DEV-38 の要否 | 1月 |
| P2 | DEV-103 の実際の 2 週間運用と実 IME の確認 | 推奨 2027-01-04〜01-17 |

## 6. 検証と限界

- 決定台帳は、追記前の全バイトが追記後の先頭と一致した。DEC-161〜169 は各 1 回だけ現れる。
- OPEN_DECISIONS は、対象の 9 行以外に変更がない。
- DEC-161〜168 は出典レポートと Plane から事後に書いた。出典の実験は再実行していない。計画を 36 本から 24 本に絞った理由（DEC-162）は記録がなく、`未確認` とした。
- 退避したデータを使った実験の再現は試していない。
- v1 の 24 件のうち、解消済み・部分解消とされた 6 件（#11〜14、18、19）は再確認していない。
- 並行セッションが動いているため、件数や main の位置は測定後に変わり得る。
