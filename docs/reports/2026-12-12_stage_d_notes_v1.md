# 段D 使用記録の初回記入 v1（2026-12-12、記入者: Claude Code）

置き場所: リポジトリ `docs/reports/`（ブランチ `docs/stage-d-notes-v1`、main 未合流）と Google Drive `Claude-Sync/inbox`。

## 1. 結果
- `Claude-Sync/relay/USAGE_NOTES.md` に未解決の3項目を記入した（記入前は0件）。
- 配備中の relay（`a56cc1e`）の写しとダミー agent で planner の指示文を生成し、3行が全文のまま「使用記録」節に入ることを確認した。
- 本番の planner による読み込みと起票は未確認。2026-12-12 15:15 JST のログでは、Antigravity が使用不可のため起票を止めている（`state.json` の期限は 2026-12-13 11:31 JST）。

## 2. 記入した内容
```
- [ ] U-001 | 2026-12-12 | 手間 | 全体 | 移動候補が7件以上の場面は出現順の先頭6件だけが出る。未使用25場面で的中111（理論上の最大131、無作為の期待値113）。言い方の規則で並べ替えるv21は113で未取込。上限値6は変えない。main へ直接入れず PR か DECISION で止める（実測由来）
- [ ] U-002 | 2026-12-12 | 不具合 | 全体 | 移動の抽出漏れ。未使用の超過20場面で正解158件中63件（v19）。最大の型は旅程の列挙（約24件、2作品に集中）。v20は63→60で未取込。main へ直接入れず PR か DECISION で止める（実測由来）
- [ ] U-003 | 2026-12-12 | 手間 | 全体 | Plotailor処方表示: 処方が少ないと summary/lines が full より長い（羅生門 summary 56行、lines 61行、full 44行）。E004以外で不合格の原稿では大量の処方が出る挙動が残る（該当原稿では未測定）。判定・閾値は変えない。main へ直接入れず PR か DECISION で止める（実測由来）
```

| 項目 | 根拠（`Claude-Sync/inbox`） |
|---|---|
| U-001 | `2026-12-12_viewer_cap_order_v1.md` §4 |
| U-002 | `2026-12-12_viewer_recall_next_v1.md` §4、§5 |
| U-003 | `2026-12-11_plotailor_prescription_after_v1.md` §4.3、§5 |

数値は各レポートからの転記で、今回は再測定していない。

## 3. 確認手順
- `C:\dev\_relay\live`（`.deployed.json` の sha `a56cc1e`）を一時フォルダに写した。
- `test/relay.test.mjs` に一時テストを1件足した。実物の `USAGE_NOTES.md` と、実物の `done/`・`blocked/` の写しを一時 drive に置き、`runOnce` で `plan.md` を生成する。
- 実行: `node --test --test-name-pattern="TMP real|planner reads open usage|without USAGE_NOTES" test/relay.test.mjs`
- 出力: tests 3、pass 3、fail 0。3件は一時テスト1件と、既存の使用記録テスト2件。
- 実物の drive、state、relay のコードは変えていない。変えたのは `USAGE_NOTES.md` への3行の追記だけである。

## 4. 限界・注意
- 3項目はエージェントの実測から出たもので、利用者の常用から出たものではない。段Dの解消件数に数えるかは未決定。
- 「main へ直接入れず PR か DECISION で止める」は planner と実装担当への文章の指示である。relay のコードはこの条件を強制しない。S サイズとして起票されて審査を通れば main に入る可能性がある。起票後の `queue/` と `proposed/` で確認する必要がある。
- planner が起票した ID（`[U-NNN]`）は再び起票されない。直りきらない場合は新しい番号で書き直す。
- 解消の `[x]` は relay が付けない。
- 文書のみの変更のため、usir の harness は実行していない。

## 5. 別件（今回は直していない）
- planner の指示文の「直近のレポート」は、`inbox` の `.md` をファイル名順に並べた末尾8件である（`relay.mjs` の `plan()`、`sort().slice(-8)`）。
- 2026-12-12 の `inbox` では、この8件は `CURRENT_STATE.md`、`HANDOFF_nishiki.md`、`HANDOFF_usir.md`、`OPEN_ISSUES.md`、`jules-*.md` 4件だった。英字で始まる名前が日付より後に並ぶため、日付付きのレポートは planner に渡らない。
- このレポートも planner には渡らない。
