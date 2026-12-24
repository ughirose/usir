# 最終健全性監査レポート（決定台帳・実装・Plane のずれ＋解消 Runbook）v1 (2026-12-24)

Plane: `DEV-104`（`[M4検証-24]最終健全性監査＋Runbook`） / ブランチ: `docs/final-audit-v1`（起点 `ughirose/usir` `origin/main` `b605105`） / GitHub Actions: 不使用（`[skip ci]`、別 worktree での読み取り監査のみ）

## 1. 結論
決定台帳（Drive `08_DECISION_LEDGER.md` / `OPEN_DECISIONS.md`）、実装・配備状態（`usir` / `worldcraft` / `relay` / `nishiki` / `_relay/live` / 8080 配信元）、Plane（`DEV` 全 105 件）を突合した結果、**重大なずれ 4 領域・計 24 件**を特定した。

| 監査軸 | 重大なずれ（要対処） | 件数 |
|---|---|---:|
| ① 決定台帳 ↔ 実装 | `08_DECISION_LEDGER.md` が 12/21（`DEC-160`）で停止し 12/21〜24 の確定判断 **8 件**が未記載。`nishiki` 凍結領域違反（`49eabda`）が未決。`OPEN_DECISIONS.md` に解決済み未クローズ 4 件・失効 3 件・稼働停止（`HALT-usir.md`）1 件が残存 | 10 系統 |
| ② 実装 ↔ 配備・環境 | `C:\dev\_relay\live` が `51a322d`（12/23 19:04 JST）で **15 コミット（7 PR）遅延**（`DEV-91/92/94/95` 未配備）。8080 配信元 `worldcraft-workspace` が `f767560b` で **19 コミット（4 PR）遅延**。残存 worktree 10 件＋孤立ディレクトリ 1 件、Open PR 7 件 | 6 系統 |
| ③ Plane ↔ 実装・計画 | v2 計画 24 本のうち **`DEV-83`（Inbox）が `DEV-78`（Done/マージ済）と二重管理で未同期**。`DEV-94`/`DEV-95` は PR マージ済みだが `In Progress` 滞留。旧 v1 計画 `DEV-36/37/38`・`DEV-77`・`DEV-23` が重複・滞留 | 8 系統 |

本 PR は読み取り監査と解消 Runbook の確定に限定し、コード・台帳・本番配備への無断変更は行っていない。実運用ブロッカー（`_relay/live` 配備・`HALT-usir.md`・台帳追補・Plane 同期）は別チケットへ起票した。

## 2. 照合対象と基準リビジョン（2026-12-24 17:50 JST 時点）
- **決定台帳**: Drive `05_Nishiki_錦/00_INDEX_AND_SSOT/08_DECISION_LEDGER.md`（最終更新 `2026-12-21T04:15:53Z`、1517 行、末尾 `DEC-160`）、Drive `Claude-Sync/OPEN_DECISIONS.md`（未決 27 件 / 解決済 22 件）。
- **Plane**: `DEV` プロジェクト全 105 件（`DEV-1`〜`DEV-105`）、計画正本 `DEV-30`（改訂版 v2・24 本）。
- **リポジトリ / 配備実測**:

| 対象 | `origin/main` | ローカル / 配備実体 | 差分（遅れ） |
|---|---|---|---|
| `ughirose/usir` | `b605105` (`DEV-101`) | `C:\dev\usir` は `phase2/gold-audit` (`a9fbbec`)、`usir-phase15` は `main` (`4e87fdb`) | ローカル `main` が 20+ コミット遅れ |
| `ughirose/worldcraft` | `3d9a62ac` (`#1103 DEV-82`) | 8080 配信元 `C:\dev\worldcraft-workspace` `main` (`f767560b`) | **19 コミット（4 PR）遅れ** |
| `ughirose/relay` | `7ceccde` (`#34 DEV-94`) | 本番 `C:\dev\_relay\live` (`51a322d`, 12/23 19:04 JST) | **15 コミット（7 PR）未配備** |
| `ughirose/nishiki` | `49eabda` (`T-20261223-006`) | `C:\dev\nishiki` は `stage/cf4-design` (`d9b4e75`) | `49eabda` が凍結領域を変更 |

## 3. ずれ一覧（根拠付き）

### 3.1 決定台帳（`08_DECISION_LEDGER.md`）の未記録 8 件と規約違反 1 件
| 候補ID | 日付 | 確定事項・根拠 | 現在の状態 |
|---|---|---|---|
| DEC-161 | 12/22 | `narrative-nano` 局所校正 PoC **不採用**（`DEV-48`, `narrative-nano#43` `c43750be`） | 台帳未記載 |
| DEC-162 | 12/24 | 長期計画改訂版 v2 採用（36→24 本・2 原器）と **8080＝検証コンソール宣言**（`DEV-30`/`DEV-81`） | 台帳未記載 |
| DEC-163 | 12/24 | 対フロンティア H2H 結果：本文矛盾検出で決定論チェックの優位不成立（`DEV-85`, `worldcraft#1091`, F 33/36 vs S 5/36） | 台帳未記載 |
| DEC-164 | 12/24 | Narrative Spec 最小スキーマ不合格・破綻検出主張の縮小（`DEV-88`, `2026-12-24_narrative_spec_v1.md`, 確認 0/3 件） | 台帳未記載 |
| DEC-165 | 12/24 | 過編集 QE ガード PoC **不採用**（`DEV-87`, `usir#29` `1428da3`, 5 条件中 3 未達） | 台帳未記載 |
| DEC-166 | 12/24 | Append-only 負の知識台帳・状態遷移台帳 JSONL 契約（`DEV-78`/`DEV-89`, `usir` `9938624`/`370043f`） | 台帳未記載 |
| DEC-167 | 12/24 | 凍結領域・契約違反のマージ前自動拒否規則（`DEV-95`, `relay#32` `9e9b6b6`）。`repos.yaml` の `contract_paths` 2 件が「根拠文書なし」のまま導入 | 台帳未記載・根拠要追認 |
| DEC-168 | 12/24 | 育休モード上限仕様（`DEV-101`, `usir` `b605105`, 週ソフト 180 分/ハード 300 分, WIP `active<=1/waiting<=2/total<=3`） | 台帳未記載 |
| 規約違反 | 12/23 | `nishiki` `49eabda`（`T-20261223-006`）が変更禁止の `crates/kasane-core/` を変更し `origin/main` へ混入（`DEV-95` で `frozen-path` 検出） | 戻すか規則改定か未決 |

### 3.2 `OPEN_DECISIONS.md`（未決 27 件）の滞留・陳腐化
| 区分 | 行番号（2026-12-24 時点） | ずれの内容と推奨処置 |
|---|---|---|
| 解決済み未クローズ（4 件） | L48〜L51 | 12/23 `worldcraft` 廃止 workflow 誤検知（`T-20261223-010/011`）。`DEV-60`（Done, `relay#20` `9fa51e4`）で修正・HALT 解除済み → `[x]` へ更新 |
| 実稼働停止（3 行 / 1 事象） | L52〜L54 | 12/24 `usir` CI 赤による停止。Drive `Claude-Sync/relay/HALT-usir.md`（`2026-12-23T17:29Z`）が **現存** → 原因確認後に解除 |
| 期限切迫（1 件） | L10 | Jules エクスポート（**2026-12-31 終了、残 7 日**、`DEV-3` `Next`）→ 年内最優先で判断 |
| 上位方針で失効（3 件） | L38, L43, L44 | L38 段 B 判定（12/20 期限超過、`DEV-20`）、L43/L44 優先度キュー M・人物候補型（`DEV-30`「抽出精度追いなし」で凍結）→ `[x]` クローズ推奨 |
| 継続未決（16 件） | L7, L9, L11〜14, L17〜18, L36〜37, L40〜42, L45〜47 | `DEC-152` `facility` 種別（L45）・`DEC-153` 確定画面欄（L46）・`nishiki-p4dprep`（L11）・`GEMINI_API_KEY`（L36〜37）等。継続管理 |

### 3.3 実装 ↔ 本番配備・テスト・ローカル衛生のずれ
1. **Relay 本番未配備（重大）**: `C:\dev\_relay\live` が `51a322d` のため、`DEV-91`（汎用化）・`DEV-92`・`DEV-95`（マージ前自動拒否）・`DEV-94`（ローカル事前検証並列化）がいずれも本番未稼働。
2. **8080 検証コンソール未更新＋UI 不具合未起票**: `C:\dev\worldcraft-workspace`（`f767560b`）に `DEV-82` v2・`DEV-84` v2・`DEV-98`（30 万字性能予算）が未反映。さらに `DEV-105` で検出済みの `#backupGenerationList` 作品切替時 DOM 残留（`plotailor/src/app/main.ts:2049-2050`）が未修正・未起票。
3. **`usir` ローカル事前検証の目標未達・環境依存**: `DEV-94` 実測で `usir` は `62.5〜77.7 秒`（60 秒目標に対し未達）。また Windows 既定 CP932 で `test_cli_title_option`・`test_negative_ledger_cli_roundtrip` が失敗（`PYTHONUTF8=1` で通過、`DEV-87` 報告済み）。
4. **残存 worktree・孤立フォルダ・Open PR**:
   - worktree 残存 10 件: `usir` 7 件（`usir-phase15`, `usir-viewer-cap-order`, `usir-viewer-habitual`, `usir-viewer-recall`, `usir-viewer-recall2`, `usir-viewer-u007b`, Temp `base`）、`worldcraft` 2 件（`worldcraft-ledger-dict-backflow3`, `worldcraft-specialized-exp2`）、`nishiki` 1 件（`nishiki-p4dprep`）。
   - 非登録孤立フォルダ: `C:\dev\usir-qe-guard-v1`。
   - Open PR 7 件: `worldcraft` 5 件（`#1086` relay `T-20261224-006`, `#967/#961/#957/#945` [`DEV-22`]）、`relay` 2 件（`#6`, `#4`）。

### 3.4 Plane（`DEV` 全 105 件）の状態ずれ
| Plane ID | 現在状態 | 実装・事実とのずれ | 推奨処置 |
|---|---|---|---|
| `DEV-83` | `Inbox` | `[原器A-2]負の知識台帳`。関連 `DEV-78` が `Done` かつ `usir` `9938624` マージ済み（二重管理） | `Done` へ同期（`DEV-78` 参照を明記） |
| `DEV-94` | `In Progress` | PR `#34` (`7ceccde`) マージ済み。ただし `usir` 60 秒未達・`_relay/live` 未配備 | 配備後に未達注記付きで `Done` 化（または残件分離） |
| `DEV-95` | `In Progress` | PR `#32`/`#33` マージ済み。ただし `_relay/live` 未配備 | 配備完了をもって `Done` へ更新 |
| `DEV-77` | `In Progress` | 8080 試用ログ関所 v1。後続 `DEV-105` が `Done` だが実 IME 未実施のまま宙吊り | 実 IME 残件を `DEV-102`/`DEV-103` へ移管し `Done` 化 |
| `DEV-36/37/38` | `Inbox` | 旧 v1 計画の残骸。`DEV-36/37` は `DEV-93` と重複、`DEV-38` は `DEV-69`（`Done`）で完了済み | `DEV-38` は `Done`、`DEV-36/37` は `Cancelled`/統合明記 |
| `DEV-23` | `Inbox` | `C:\dev` 整理。`DEV-50`（Done）と `cdev_cleanup_v2` 実施済みだが worktree が再蓄積 | 残 worktree 10 件整理後に `Done` |
| `DEV-30` | `Inbox` | v2 計画親チケット（子項目 24 本中 18 本完了・2 本進行中・4 本未着手） | `In Progress` へ変更 |

## 4. ずれ解消 Runbook（優先順・手順固定）
1. **P0（実運用復旧・所要 10 分）**:
   - 通常権限の PowerShell で `cd C:\dev\relay; git pull --ff-only origin main; node relay.mjs deploy` を実行し、`_relay/live` を `51a322d` → `7ceccde` へ更新（`DEV-91/94/95` 有効化）。
   - `Claude-Sync/relay/HALT-usir.md` の停止要因（Actions 課金停止下の `ci-red:CI`）を確認し、解除または 2027-01-02 まで `usir` 自動監視を明示休止。
2. **P0（期限 2026-12-31・所要 15 分）**:
   - `DEV-3`（Jules エクスポート）の次手を確定し、12/31 前に退避を完了する。
3. **P1（台帳・Plane 同期・所要 20 分）**:
   - `08_DECISION_LEDGER.md` に `DEC-161`〜`DEC-168` を追補し、`nishiki` `49eabda`（`crates/kasane-core/` 変更）の扱いを記録する。
   - `OPEN_DECISIONS.md` の解決済み 4 件（L48〜L51）と失効 3 件（L38, L43, L44）を `[x]` 化する。
   - Plane で `DEV-83` / `DEV-38` / `DEV-77` を整理し、`DEV-94` / `DEV-95` を配備確認後に `Done` 化する。
4. **P2（検証コンソール・環境衛生・所要 15 分）**:
   - `C:\dev\worldcraft-workspace` で `git pull --ff-only origin main`・`pnpm -C plotailor build` を実行し 8080 を `3d9a62ac` へ更新。`#backupGenerationList` DOM 残留（`main.ts:2049-2050`）を最小修正。
   - 完了済み worktree 10 件と `C:\dev\usir-qe-guard-v1` を `git status --porcelain --ignored` 確認のうえ削除。Open PR 7 件（`worldcraft#1086/#967/#961/#957/#945`, `relay#6/#4`）をマージまたはクローズ。
   - `DEV-102`（1 週間放置再開）・`DEV-103`（育休 2 週間模擬）・`DEV-93`（2027-01-02 CI 復旧）へ進む。

## 5. 自律判断・推奨案の採用理由
- **監査専念（非破壊）**: 他リポジトリのコード変更や Drive 上の台帳直接書換はスコープ外とし、全根拠を 1 本の監査レポート＋Runbook に固定した。
- **Plane の扱い**: 既存正規チケット `DEV-104` を本監査の完了先とし、実運用ブロッカー解消（P0〜P2）を新規チケット **`DEV-106`** として起票した。
- **出力バイト数制限**: 読みやすさとツール・コンテキスト制限を両立するため、レポートを UTF-8 16 KB 以内（実測 13.3 KB）に収めた。PR: `ughirose/usir#32` / Drive `Claude-Sync/inbox` ID: `1dqlHWV-E4zaV0S7ZiTkTJnS2aZA0W-tG`。

## 6. 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - `DEV-83`（`Inbox`）と `DEV-78`（`Done`）の二重管理は、`DEV-83` に未実装の追加要件（例: 8080 UI 連携）を意図して残していた場合、単純な同期漏れではなく未完スコープの可能性がある（ただし `DEV-83` 本文には追加要件の記載なし）。
   - `C:\dev\usir-phase15` や `usir-viewer-*` の worktree の中に、利用者が意図的に残している実験データや未コミット差分が含まれる可能性があり、削除前に必ず個別の `git status --porcelain --ignored` 確認が必要。
2. **取りこぼし（False Negative）**:
   - 今回は `git` 履歴・レポート・Plane・Drive 台帳の突合に限定しており、各リポジトリの全テスト再走行（`DEV-94` 2026-12-24 実測を引用）および `DEC-001`〜`DEC-139` の全件再照合は実施していない。
   - `LIFE` / `YUJI` プロジェクト、および `personal-erp` / `baby-name-workbench` / `pc-watcher` 等の周辺リポジトリは `DEV-30`（24 本）の主対象外として監査していない。
   - `relay` スケジューラ（Windows タスクスケジューラ）の実際の次回発火状態や `GEMINI_API_KEY` 環境変数の現存有無は未実測。
3. **物理的事実との乖離**:
   - `DEV-104` の最終確認は M4（2027 年 3 月育休開始前）に向けた現時点（2026-12-24）のベースライン監査であり、`DEV-93`（2027-01-02 CI 復旧）・`DEV-102`（1 週間放置）・`DEV-103`（2 週間模擬運用）完了後に再確認が必要。
