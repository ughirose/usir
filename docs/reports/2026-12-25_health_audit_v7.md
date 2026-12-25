# 健全性監査 v7（2026-12-25）

Plane: DEV-106。前回は `2026-12-25_health_audit_v6.md`。測定は 2026-12-25 11:06〜11:16 JST、Lattice ローカル、監査対象は読み取りのみ。GitHub Actions は不使用。見つけたずれは修正していない。

## 1. 結論

- v1 §2 の 24 件の現況: **解消 23、統合して終了 1（#22）、残存 0**。v6 から変わらない。
- v6 で再発としていた 8080 配信元の遅れは解消した。HEAD と `origin/main` はともに `47256a4a`。
- v6 で未実行だった worldcraft と nishiki のテストを実行した。並列実行では、処理時間の上限を超える失敗が nishiki で 1 件、worldcraft で 3 件出た。4 件とも、負荷を下げた再実行では成功した（§3-1）。機能の誤りを示す失敗は見つからなかった。
- 新しいずれを 2 件確認した（§4-1、§4-2）。
- 育休開始前の最終確認としては完了していない。DEV-3、DEV-93、DEV-103 が未完了のため。

## 2. 24 件の現況

番号は v1 §2 のもの。「再測定」は今回測ったもの、「記録」は過去の監査の結果によるもの。

| # | 項目 | 現況 | 今回の根拠 |
|---|---|---|---|
| 1〜8 | DEC-161〜168 の追補 | 解消 | 再測定。決定台帳 1607 行、DEC-161〜170 の見出しが各 1 件 |
| 9 | nishiki `49eabda` | 解消 | 再測定。台帳 L1594-1595 に記録。`origin/main` の先端は `49eabda` |
| 10 | OPEN_DECISIONS の滞留 | 解消 | 再測定。未決 16 / 済 33。v6 と同じ |
| 11 | relay 本番の未配備 | 解消 | 再測定。本番 `49b493d` と `origin/main` `d0c37f5` の差は docs 8 ファイルだけ |
| 12 | 8080 配信元の遅れ | 解消 | 再測定。遅れ 0 コミット（11:14 時点）。8080 は応答 200 |
| 13 | `#backupGenerationList` の残留 | 解消 | コードだけ再確認。`BackupController.ts:92-98` と回帰テストが main にあり、テストは成功 |
| 14 | usir 事前検証（時間と CP932） | 解消 | CP932 は再測定（§3）。時間は v1 の記録（47.4〜47.8 秒） |
| 15 | worktree 10 件と孤立フォルダ | 解消 | v4 の記録。別の孤立フォルダは §4-6 |
| 16 | Open PR 7 件 | 解消 | 再測定。worldcraft、relay、nishiki、usir とも Open PR 0（本レポートの PR を作る前） |
| 17〜20 | DEV-83、94、95、77 | 解消 | 再測定。4 件とも Done |
| 21 | DEV-36/37 | 解消 | 再測定。2 件とも Cancelled（DEV-93 に統合） |
| 22 | DEV-38 | 統合して終了 | 再測定。Cancelled（DEV-93 に統合） |
| 23 | DEV-23 | 解消 | 再測定。Done |
| 24 | DEV-30 | 解消 | 再測定。In Progress |

v1 §3 の 4 件: 3-2（CP932 の 2 件目）は解消を維持。3-3（復元後の下書き通知）は DEV-116 が Done のまま。3-1（Runbook の HALT 記述）と 3-4（antigravity の利用量取得）は再測定していない。

## 3. テスト結果

「並列」は、3 リポジトリのテストを同時に動かした時の結果。

| 対象 | コミット | 並列 | 失敗分の再実行 |
|---|---|---|---|
| nishiki Rust（`--workspace --exclude kasane-wasm`） | `49eabda` | 1172 passed、1 failed、5 ignored（ビルド込み 241 秒） | 成功 |
| nishiki `cm6-kasane`（Node） | `49eabda` | 8 passed | — |
| worldcraft `plotailor`（editor、257 ファイル） | `47256a4a` | 2599 passed、1 failed、2 skipped | 成功 |
| worldcraft `worldcraft` | `47256a4a` | 746 passed | — |
| worldcraft `packages/*`（4 パッケージ） | `47256a4a` | 161 passed | — |
| worldcraft `narrative-nano`（submodule `19cf96c`） | `47256a4a` | §3-2 | 成功 |
| usir Python（133 ファイル、10 分割） | `7a44de0` | 1528 passed、32 skipped、失敗 0（197 秒） | — |
| usir `test_pc_rebuild.py` | `d98ac87` | 10 passed（単独） | — |

### 3-1. 処理時間の上限を超えた 4 件

| テスト | 上限 | 並列 | 再実行 |
|---|---|---|---|
| nishiki `test_stress_2_malformed_markdown_fuzzing`（1 万行の監査、debug ビルド） | 30 秒 | 48.7 秒 | このファイルの 7 件全体で 20.7 秒 |
| plotailor `context-pack.test.ts` の「build → verify の終了コード」 | 60 秒 | 時間切れ | 16.4 秒 |
| narrative-nano Pro v14 の Wasm 遅延（P50） | 150 ms | 249 ms | 成功（値は記録していない） |
| narrative-nano Ultra v15 の Wasm 遅延（P50） | 150 ms | 241 ms | 成功（値は記録していない） |

再実行は各 1 回。最初の 2 件は単独、narrative-nano の 2 件は 1 ワーカーで一緒に実行した。原因は同時実行の負荷と判断した。

### 3-2. narrative-nano

- 新しい worktree のままでは 138 件中 26 件が失敗した。git 管理外の `dist/models` と `dist/datasets` がないため。
- 配信元 `C:\dev\worldcraft-workspace` の `dist` をテスト用 worktree にコピーすると、140 件中 138 件が成功した。残る 2 件は §3-1 の遅延テストで、再実行で成功した。

### 3-3. usir Python

- 環境は Python 3.12.10、既定の文字コード cp932、`PYTHONUTF8` と `PYTHONIOENCODING` は未設定。
- v6 との合計の差 21 件は、PR 59 で加わった `test_negative_ledger_v8.py` の 21 件と一致する。
- スキップ 32 件の内訳: PyTorch がない 18、nishiki の実行ファイルかキャッシュがない 10、`usir-core` をビルドできない 2、青空文庫のキャッシュがない 2。v6 より 2 件多いのは、今回の worktree に `node_modules` を入れておらず、`usir-core` をビルドできなかったためと推測する。
- 測定中に main が `7a44de0` から `d98ac87`（PR 62）へ進んだ。Python のテストで変わったのは `test_pc_rebuild.py` だけなので、このファイルだけを追加で実行した。

## 4. ずれ

新規:

1. **DEV-20 が期限 2026-12-20 を過ぎて Inbox のまま**: 「段B判定（12/20）前の未決事項を決める」。OPEN_DECISIONS では、12/18 の段 B に関する項目に `[x]` が付いている（L38、L39）。DEV-20 が挙げる未決 5 点がすべて決着したかは照合していない。
2. **処理時間に上限のあるテストが、同時実行の負荷で失敗する**: §3-1 の 4 件。複数のセッションが並行してテストを動かすと、変更と関係なく失敗し得る。

v6 から継続（変化なし）:

3. **新しい worktree では、README の手順だけで usir の TypeScript のテストが通らない**: README に `pnpm run build` と `python/.venv` の説明がない。
4. **usir `scripts/harness.py` は `node_modules` がないと Vitest を省略し、成功として扱う**。
5. **`C:\dev\usir` の `python/.venv` に `pyyaml` と `jsonschema` がない**。
6. **孤立フォルダ `C:\dev\worldcraft-headless-audit-v2`**: ファイル 0 件。v6 の「フォルダ 851 個」は、ジャンクション 551 個を含む数だった。実体のフォルダは 300 個。削除していない。
7. **DEV-3 の 2 か所目の保存先**: Plane の決定は Google Drive だが、確認できたコピーは G: だけ。Google Drive は 4 階層目までを名前で探し、データのコピーは見つからなかった。
8. **relay `T-20261225-001`**: antigravity を使えず、10:45 JST の定期実行でも queue に戻った。期限の記録は 2026-12-27 11:31。

解消: 8080 配信元の遅れ（v6 §4-1）。

## 5. 残作業

| 優先 | 作業 | 期限・担当 |
|---|---|---|
| P0 | DEV-3: Jules の画面で設定類を控える（12/29）、完了判定（12/30） | **2026-12-31**、本人 |
| P0 | DEV-3: Google Drive にも置くかの確認。置く場合は暗号化が必要 | 2026-12-30 まで、本人の判断 |
| P1 | relay `T-20261225-001` の扱い（antigravity の復帰待ち） | 2026-12-27 11:31 |
| P1 | `contract_paths` の根拠の追認。台帳の DEC-167（L1578）は、利用者の追認を「未確認」としたまま | 本人の判断 |
| P1 | DEV-93 CI 復旧 | 2027-01-02 以降 |
| P1 | DEV-112: NordVPN の GUI で設定を切り替え、接続下で確認（PR 61 の報告による。今回は測定していない） | 本人 |
| P2 | DEV-20 を閉じるか、残る未決事項を書き直す（§4-1） | 本人の確認後 |
| P2 | README にビルドの手順を足し、`harness.py` の省略を失敗か別の終了コードにする（§4-3、§4-4） | 次の作業枠 |
| P2 | `C:\dev\usir` の `python/.venv` の同期（§4-5） | 次の作業枠 |
| P2 | `worldcraft-headless-audit-v2` の削除 | 本人の確認後 |
| P2 | DEV-103 の 2 週間運用と実 IME の確認 | 推奨 2027-01-04〜01-17 |

## 6. 検証と限界

- usir の TypeScript（v6: 441 passed）と relay（v6: 178 passed）は、v6 の測定から対象のコードが変わっていないため再実行していない。
- E2E、`kasane-wasm`、nishiki の `obsidian-kasane`、各リポジトリの `scripts/harness.py` は実行していない。
- worldcraft は、editor を 2 分割し、パッケージごとに `vitest run` を直接実行した。`pnpm test` を通した確認ではない。editor の `testTimeout` は 60 秒に延ばした。
- 8080 は応答コードと配信元のコミットだけを確認した。画面操作、再ビルド、再起動はしていない。
- DEV-3 の G: のコピーは件数とサイズだけを確認した（3,732 ファイル、33,767,197,083 バイトで記録と一致）。SHA-256 は再照合していない。
- 決定台帳は見出しと該当行だけを確認し、内容の正しさは再検証していない。
- relay の 11:15 の定期実行は、確認した時点で実行中だった。結果は見ていない。
- 並行セッションが動いているため、件数や main の位置は測定後に変わり得る。
