# 最終健全性監査の再確認（前倒し）v1（2026-12-24）

DEV-104（`2026-12-24_final_audit_v1.md`、17:50 時点）の差分再監査。測定は 23:53〜24:00 JST、Lattice ローカル、読み取りのみ。GitHub Actions は不使用。検出したずれは修正していない。

## 1. 結論

- 前回 24 件の現況: **解消 5、部分解消 1、残存 18**。
- 実行環境は動いている。relay 本番は最新コードと同等、HALT / STOP はなし、8080 は応答 200、再開検査は FAIL 0 / WARN 11 / OK 26。
- 残存の大半は記録側（決定台帳、OPEN_DECISIONS、Plane）と整理作業。DEV-106 の P1 は 1 件も反映されていない（DEV-94/95 の Done 化を除く）。
- 新しいずれを 4 件確認した（§3）。
- **育休開始前の最終確認としては完了していない。** DEV-93（2027-01-02 の CI 復旧）と DEV-103 の実際の2週間運用が未到来のため。

## 2. 前回 24 件の現況

前回報告は件数を「10 / 6 / 8 系統」とだけ示し、通し番号がない。下の番号は本書で割り当てた（DEV-36/37 と DEV-38 は推奨処置が違うため別件）。

| # | 前回の指摘 | 現況 | 根拠 |
|---|---|---|---|
| 1〜8 | DEC-161〜168 が `08_DECISION_LEDGER.md` に未記載 | 残存（8件） | 最終更新は 12/21 13:15、1517 行、末尾 DEC-160 のまま |
| 9 | nishiki `49eabda` の凍結領域変更が未決 | 残存 | `origin/main` の先端のまま。変更は `crates/kasane-core/src/formatter.rs` 1ファイル。台帳に記載なし |
| 10 | `OPEN_DECISIONS.md` の滞留 | 残存 | 未決 26 / 済 23。L48〜51（解決済み）、L38・43・44（失効）が未決のまま。L52・53 は HALT 解除後も未決 |
| 11 | relay 本番の未配備 | 解消 | 本番 `49b493d`。`origin/main` `92b2315` との差は docs のレポート 2 本だけ |
| 12 | 8080 配信元の遅れ | 解消 | `f89ef25b`。`origin/main` より 4 コミット遅れるが、差分は docs・scripts・tests の 7 ファイルで `src` は同じ |
| 13 | `#backupGenerationList` の残留 | 解消 | DEV-108 で修正。`BackupController.ts:92-98` と回帰テストあり（今回は画面で再確認していない） |
| 14 | usir 事前検証の 60 秒超過と CP932 での失敗 | 部分解消 | 時間は 47.4〜47.8 秒（`usir_halt_v1` の記録）。CP932 の失敗は `test_cli_title_option` に残る（既定で失敗、`PYTHONUTF8=1` で成功） |
| 15 | worktree 10 件と孤立フォルダ | 残存 | 同じ 10 件が残る。`C:\dev\usir-qe-guard-v1` は空フォルダ |
| 16 | Open PR 7 件 | 残存 | 同じ 7 件（worldcraft #1086 #967 #961 #957 #945、relay #6 #4） |
| 17 | DEV-83 が DEV-78 と二重管理 | 残存 | Inbox |
| 18 | DEV-94 の滞留 | 解消 | Done |
| 19 | DEV-95 の滞留 | 解消 | Done |
| 20 | DEV-77 の滞留 | 残存 | In Progress |
| 21 | DEV-36/37 が DEV-93 と重複 | 残存 | どちらも Inbox |
| 22 | DEV-38 は DEV-69 で完了済み | 残存 | Inbox |
| 23 | DEV-23（`C:\dev` 整理） | 残存 | Inbox（#15 が前提） |
| 24 | DEV-30（計画の正本）の状態 | 残存 | Inbox |

worktree の削除前の注意: 9 件すべてに未コミットの変更があり（Temp の `base` は未確認）、`usir-viewer-cap-order` 4、`usir-viewer-habitual` 2、`usir-viewer-recall2` 4、`nishiki-p4dprep` 4 コミットが `origin/main` の履歴にない。

## 3. 新しいずれ

1. **Runbook の記述が古い**: `docs/runbooks/leave_operations_1page.md:73` は「`HALT-usir.md` が現存、usir 自動実行は停止中」とするが、HALT は解除済み。育休中に誤った判断につながる。
2. **CP932 依存がもう1件**: `test_state_ledger.py::test_cli_end_to_end_and_stress_100` が既定の文字コードで失敗する（UTF-8 として読めない出力）。`PYTHONUTF8=1` では 5/5 成功。`scripts/viewer/state_ledger.py` には、`leave_mode.py` や `negative_ledger.py` にある出力の UTF-8 指定がない。
3. **復元後の古い下書き通知（8080）**: 世代から復元して再読み込みすると、復元前の本文を戻すか尋ねる通知が出る。`2026-12-24_backup_rotation_v2.md` §4 で確認済み・未修正。Plane を「下書き」で検索した範囲では起票がない。
4. **antigravity の利用量取得が失敗**: 再開検査の WARN。記録は「Please sign in」。本人の再ログインが必要。

## 4. 実測

| 項目 | 結果 |
|---|---|
| relay 全テスト（`92b2315`） | 178 / 178 成功。5 分割で並列実行、最長 70 秒 |
| usir の育休モード・台帳テスト（5ファイル） | 既定の文字コードで 39 成功 / 1 失敗（§3-2） |
| 定期実行 | `Relay` 23:45 終了コード 0、次回 00:15。`ClaudeCodeToDriveSync` 22:53 終了コード 0 |
| relay の処理状況 | 1日の上限 6/6（ブレーキ `halve_cap`）で待機。queue 1、blocked 25 |
| Runbook の参照先 | 文書・スクリプト 9 件すべて実在 |
| Runbook の初回準備 | `C:\dev\usir-leave`、時間台帳、`baseline.json` は未作成 |
| C: の空き | 196 GB |

## 5. 残作業（推奨順）

| 優先 | 作業 | 期限・担当 |
|---|---|---|
| P0 | DEV-3 Jules エクスポートの次手を決めて退避 | **2026-12-31** |
| P0 | Runbook §5 の HALT 記述を直す（§3-1） | 次の作業枠 |
| P1 | DEC-161〜168 の追補、OPEN_DECISIONS の 9 行（L38・43・44・48〜53）の整理 | 次の作業枠 |
| P1 | nishiki `49eabda` を戻すか規則を改めるか | 本人の判断 |
| P1 | antigravity の再ログイン | 本人 |
| P1 | DEV-93 CI 復旧と、usir の `ci: true` への復帰 | 2027-01-02 以降 |
| P2 | 下書き通知と CP932 の 2 件を修正 | 1月 |
| P2 | Plane の状態整理、worktree 10 件、Open PR 7 件 | 1月 |
| P2 | DEV-103 の実際の2週間運用（M1〜M8） | 推奨 2027-01-04〜01-17 |

## 6. 未検証と限界

- usir・worldcraft・nishiki の全テストは再実行していない。
- relay が usir の実タスクを完了できるかは、上限到達中のため確認できていない。
- `ci.yml` の修正は Actions 上で未検証。usir は `ci: false` のため、Linux 上の確認がない状態が続く。
- 初期化した Windows での PC 再構築、実際の1週間放置、実 IME の操作は未実施。
- LIFE / YUJI と、personal-erp などの周辺リポジトリは対象外。
- 並行セッションが動いていたため、main の位置や件数は測定後に変わり得る。
