# Windows PC 30分再構築 最終確認レポート v4 (2026-12-25)

Plane: `DEV-147`（`[常用の床-17]PC再構築最終確認 v4`、`DEV-127` フォローアップ） / ブランチ: `feat/pc-rebuild-30m-v4` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル実測のみ）

## 結論
1. **新規クローン隔離リハーサルで、v3 まで見逃されていた「再構築直後の全 TS テスト失敗（12/39 ファイル失敗）」を検出し解消した**:
   - 修正前の `rebuild_pc.ps1 -RunSmokeTests` は新規クローンに対して `ok=True`（`13/13`、`22.92s`、exit 0）を返したが、直後に `pnpm test` を実行すると **`12 failed | 27 passed (39)`（exit 1）** となった。
   - 原因は Phase 4 が `pnpm install` と `uv sync --locked` のみで `pnpm run build` を実行せず、`packages/usir-core/dist/index.js` が未生成のまま完了していたこと、かつ Phase 5 スモークテストが `usir-core` 内部テスト（`usir-forge.test.ts`）のみで `dist` 不在を検知できなかったこと（偽陽性）。
   - `rebuild_pc.ps1` Phase 4 に `pnpm --dir <TargetDir> run build`（実測 `4.51s`）を追加し、`verify_pc_env.ps1 -RunSmokeTests` に `repo:ts_dist`（`packages/usir-core/dist/index.js` 存在検査）を追加した。
2. **v3 自己監査の残課題（`407 Proxy Authentication Required` 偽陽性）を修正し、回帰テストを 8 件 → 10 件へ拡充した**:
   - `Test-HttpsEndpoint` の到達判定から HTTP `407` を除外（`200..499` かつ `!= 407`）。
   - `tests/test_pc_rebuild.py` に Phase 4 `pnpm-build` 計画確認テストと、`dist/index.js` 欠落時に `verify_pc_env.ps1 -RunSmokeTests` が exit 1 で停止する負例テストの 2 件を追加し、**`10 passed`（`11.94s`、exit 0）** を確認した。
3. **修正後スクリプトで最終確認一式（新規クローン本実行＋直後の全 TS テスト＋冪等2回目再実行）を全通で完了した**:
   - **修正後 Run 1（新規クローン）**: **`26.98s`**（`ok=True`、`required=14/14`、`optional_missing=0`、exit 0）。
   - **再構築直後の全 TS テスト（手動ビルドなし）**: **`39 passed (39)` / `441 passed (441)`（`7.87s`、exit 0）**。
   - **修正後 Pass 2（冪等2回目再実行）**: **`23.99s`**（`ok=True`、`required=14/14`、exit 0）。
   - **30分（`1,800s`）予算との最終照合**: v3 実測の Phase 1 全6件 DL（`28.17s` / `409.03 MiB`）＋コールドキャッシュ構築（`31.98s` / `408.09 MiB`）に v4 追加の TS ビルド（`4.51s`）を合算しても自動工程は **`64.66s`** に収まり、残余 **`1,735.34s`（約28.9分）** を未実測の手動・OS工程へ確保した状態で最終確認を完了した。

## 修正前後の実測結果（全数計上・Actions 不使用）

| 実行条件 | Phase 0 | Phase 1 | Phase 2 | Phase 3 | Phase 4 | Phase 5 | 合計 | 結果 / 補足 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 現用機 `verify_pc_env.ps1`（読取専用） | — | — | — | — | — | — | **1.23s** | exit 0（`11/11`、optional 欠落 0、`gh` 認証済） |
| 修正前 Run 1（新規クローン） | — | — | — | — | — | 13.56s | **22.92s** | exit 0（`13/13`）→ 直後 `pnpm test` が **12/39 失敗（exit 1）** |
| 修正前クローンへ `pnpm run build` + `pnpm test` | — | — | — | — | — | — | **4.51s + 6.76s** | build exit 0 → `pnpm test` **39/39（441 passed、exit 0）** |
| **修正後 Run 1（新規クローン・ビルド込み）** | 0.047s | 0.623s | 0.371s | 3.696s | 8.468s | 13.757s | **26.98s** | exit 0（`14/14`、`repo:ts_dist=True`） |
| **修正後 Run 1 直後の全 `pnpm test`** | — | — | — | — | — | — | **7.87s** | exit 0（**39 passed / 441 tests passed**、手動ビルド不要） |
| **修正後 Pass 2（冪等2回目再実行）** | 0.063s | 0.783s | 0.380s | 0.997s | 5.393s | 16.347s | **23.99s** | exit 0（`14/14`、冪等性確認済） |
| 自動回帰テスト（`test_pc_rebuild.py`） | — | — | — | — | — | — | **11.94s** | exit 0（**10 passed**、v3 比 +2 件） |

## 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 採用理由 |
|---|---|---|
| Plane チケット | `DEV` に新規チケット `DEV-147`（`[常用の床-17]PC再構築最終確認 v4`）を起票 | `DEV-127` は v3 で `Done` 済みであり、最終確認 v4 の修正・検証・PR マージを独立追跡するため。 |
| Phase 4 TS ビルド追加 | `rebuild_pc.ps1` Phase 4 に `pnpm --dir $TargetDir run build` を組み込み | 健全性監査 v6（§3-2）および今回実測で、`pnpm install` だけでは `pnpm test` が 12/39 失敗することを確認したため。所要増分は 4.51s と軽微。 |
| `repo:ts_dist` 検査の配置 | `verify_pc_env.ps1` の `-RunSmokeTests` 指定時のみ必須化 | 読取専用の環境確認（ビルド前のクリーン worktree）を壊さず、スモーク検証時の偽陽性（未ビルド通過）だけを確実に遮断するため。 |
| Drive `Claude-Sync/inbox` 提出経路 | Google Drive マウント（`F:\マイドライブ\Claude-Sync\inbox`）へ直接配置 | `gdrive` CLI が Google API 403 `RATE_LIMIT_EXCEEDED`（consumer project `1071006060591`）を返したため、同一同期先マウントへ確実に配置した。 |

## 変更ファイル
- `scripts/pc_rebuild/rebuild_pc.ps1`（Phase 4 に `pnpm run build` 追加、`Test-HttpsEndpoint` から HTTP `407` を除外）
- `scripts/pc_rebuild/verify_pc_env.ps1`（`-RunSmokeTests` 時に `repo:ts_dist` 検査を追加、未ビルド時は即時 FAIL 化）
- `python/tests/test_pc_rebuild.py`（`pnpm-build` 計画テスト・`dist` 欠落負例テストの 2 件を追加し計 10 件）
- `docs/runbooks/pc_rebuild_30m.md`（Phase 4 ビルド手順・Phase 5 `dist` 検証条件・v4 仕様を反映）
- `docs/reports/2026-12-25_pc_rebuild_v4.md`（本レポート）

## 自己監査（死角・誤爆・取りこぼし・物理的事実との乖離）
1. **誤爆（False Positive）**:
   - `repo:ts_dist` は `packages/usir-core/dist/index.js` の存在のみを検査するため、過去にビルド済みだがソース更新後に未再ビルド（陳腐化）の状態までは検知できない（`rebuild_pc.ps1` 本実行では毎回 `pnpm run build` が走るため新規再構築時は解消される）。
2. **取りこぼし（False Negative）**:
   - `verify_pc_env.ps1` を `-RunSmokeTests` なしで実行した場合は `repo:ts_dist` を検査しない。また、隔離リハーサル用の一時ディレクトリ削除時、Windows PowerShell 5.1 の `Remove-Item -Recurse` は `node_modules/.pnpm` 配下の長大パスで失敗する事象を確認した（`robocopy /MIR` による空ディレクトリ同期で完全削除を確認済み）。
3. **物理的事実との乖離**:
   - 本回の新規クローンリハーサル（`26.98s`）はローカル `pnpm`/`uv` キャッシュが温かい状態での計測であり、コールドキャッシュ転送（`31.98s`）および `winget download`（`28.17s`）は v3 の実測値を参照している。また、クリーン Windows 初期化機における MSI/EXE 展開、`Machine_X64_wix` 2件（`GitHub.cli` / `OpenJS.NodeJS.24`）の UAC 承認、ブラウザ対話 OAuth（GitHub / Drive / Plane）、`DEV-96` 世代バックアップ復元は既存稼働機上で非破壊実測できないため、残余約 28.9 分のマージン内に分離計上している。
   - `gdrive` CLI は Google API 側の 403 `RATE_LIMIT_EXCEEDED` で失敗したため、Drive 提出は同期済みマウント `F:\マイドライブ\Claude-Sync\inbox\2026-12-25_pc_rebuild_v4.md` 経由とした（ファイル配置済み、Drive クラウド反映は Google Drive for Desktop のバックグラウンド同期依存）。
