# CI 復旧リハーサル（年始 CI 最小限復旧手順のローカル検証）v1 (2026-12-23)

作成：2026-12-23（JST）。Plane：`DEV-67`（関連：`DEV-36`、`DEV-46`）。
配置先：リポジトリ `usir` の `docs/reports/2026-12-23_ci_rehearsal_v1.md`（ブランチ `docs/ci-rehearsal-v1`）および Google Drive `Claude-Sync/inbox/2026-12-23_ci_rehearsal_v1.md`。
制約遵守：GitHub Actions 不使用、別 worktree（scratch 配下）で作業し完了後に自分の worktree を削除、localhost アップロード回避（`gdrive` CLI 直接アップロード）、出力バイト数制限、長時間監視なし。

---

## 1. 結論

- `worldcraft/docs/reports/2026-12-17_ci_pause_v1.md` 第 4 節の「再開手順（2027-01-01 以降）」を別 worktree で検証した結果、**そのまま実行すると失敗またはドキュメント破壊を起こす不備・矛盾を 4 件特定**した（第 3 節）。
- 2026-12-15 以降「未確認」とされていたブランチ保護（required status checks）のリスクは、読み取り専用 API 実測により **全 5 リポで該当なし（ブロックしない）** と確定した（private 4 リポは Free プランで機能無効 HTTP 403、public の `usir` は保護なし HTTP 404）。
- ローカル CI パリティ（`relay/tools/ci-parity/ci-parity.mjs --ref origin/main`）は終了コード 0・全対象リポ `gap 0` を再確認した。
- `usir` の `origin/main`（`28e341d`）別 worktree で `.github/workflows/ci.yml` 全 4 手順をローカル実測し、すべて終了コード 0（合計 22.5 秒、39 test files / 438 passed / 1 skipped）を確認した。

---

## 2. 全 5 リポのワークフロー現状（2026-12-23、origin/main）

| リポ | 公開区分 | 最小自動 CI ファイル | 現在の `on:` トリガー | ブランチ保護 | 年始復旧での扱い（推奨） |
|---|---|---|---|---|---|
| `worldcraft` | private | `typecheck-refs.yml` | `workflow_dispatch` のみ（一時停止中） | 無効（Free / HTTP 403） | **最優先復旧対象**。単一ファイル復元で `push: [main]` + `paths-ignore` + `workflow_dispatch` に戻す |
| `kasane` | private | `ci.yml` | `workflow_dispatch` のみ（一時停止中） | 無効（Free / HTTP 403） | DEC-061 frozen 扱いだが 2026-12-23 に `cef36e4`（DEV-54）あり。戻す場合は **`workflow_dispatch:` を必ず残す** |
| `nishiki` | private | `ci.yml` | `push: [main]`（`paths-ignore` あり、`workflow_dispatch` なし） | 無効（Free / HTTP 403） | トリガー変更不要（枠回復後の初回実コード push で自動再開）。手動疎通が必要なら `workflow_dispatch:` 追加 |
| `personal-erp` | private | `ci.yml` | `push: [main]`（`paths-ignore` あり、`workflow_dispatch` なし） | 無効（Free / HTTP 403） | 同上（ただし `relay` の `ci-parity.mjs` 管理外） |
| `usir` | public（非課金） | `ci.yml`（`ts`） | `push: [main]` + `workflow_dispatch`（`paths-ignore` なし） | 保護なし（HTTP 404） | **稼働中・変更不要**。直近 3 run（2026-12-22 `51015904526` 含む）すべて `success` |

※各リポの `ci-heavy.yml` / `editor-ci.yml` / `nishiki-pr-audit.yml` / `perf-benchmark.yml` / `root-perf.yml` はすべて `workflow_dispatch` のみのまま維持する。

---

## 3. 既存再開手順（`2026-12-17_ci_pause_v1.md` 第 4 節）の不備 4 件

### 不備 1：手順 1「枠の回復確認コマンド」が機能しない（3 重不備）
- 既存記載：`gh run list --repo ughirose/worldcraft -L 3 --json status,conclusion | head -c 600`
- 実測結果（2026-12-23）：
  1. `typecheck-refs.yml` は 2026-12-17 から `workflow_dispatch` のみのため、最新 3 件は 2026-12-16 の失敗 run（`49877897158`、`49870985758`、`49851456049`）で固定されている。2027-01-01 にそのまま実行しても過去失敗しか返らず、枠回復の判定にならない。
  2. `--json status,conclusion` には課金停止注記（`payments have failed`）が含まれない。
  3. Windows PowerShell 5.1 には `head -c 600` が存在しない。
- 補足：`gh api /users/ughirose/settings/billing/actions` を試したところ、現行トークン（scopes: `gist, read:org, repo, workflow`）には `user` スコープが無く HTTP 404 を返した。

### 不備 2：手順 2 の「`git revert` する」で一時停止レポートと引継ぎ台帳が削除される
- 既存記載：「または本 PR のマージコミットを `git revert` する」
- 別 worktree での実測結果：
  - `worldcraft`（`8bafd926`）で `git revert --no-commit a63fa609` を実行すると **終了コード 0 で無警告成功** するが、以下の 5 ファイルが巻き戻される：
    - `M .github/workflows/typecheck-refs.yml`
    - `M docs/handoff/2026-12-16_current-state-v10.md`
    - `D docs/handoff/2026-12-17_ci-pause.md`（削除）
    - `M docs/reports/2026-12-16_current_state_v10.md`
    - `D docs/reports/2026-12-17_ci_pause_v1.md`（削除）
  - `kasane`（`cef36e4`）で `git revert --no-commit 97e5cc0` を実行しても **終了コード 0 で無警告成功** するが、以下の 3 ファイルが巻き戻される：
    - `M .github/workflows/ci.yml`
    - `D docs/handoff/2026-12-17_ci-pause.md`（削除）
    - `D docs/reports/2026-12-17_ci_pause_v1.md`（削除）
- 対策：**`git revert` は禁止**とし、ワークフローファイル単体の復元（`git checkout <commit>~1 -- <path>` または手動編集）を使う。

### 不備 3：手順 3「`workflow_dispatch` で 1 回手動実行」と `kasane` 復元 YAML の矛盾
- `kasane`（`cef36e4`）で `git checkout 97e5cc0~1 -- .github/workflows/ci.yml` を実行して PyYAML 検証した結果：
  - `on` = `{"push": {"branches": ["main"], "paths-ignore": ["docs/**", "**/*.md", ".github/workflows/**"]}}`
- **`workflow_dispatch:` が消失する**ため、手順 3 の手動 1 回確認が実行できない（かつ `.github/workflows/**` が `paths-ignore` のため PR マージ時の push でも起動しない）。
- 対策：`kasane` の `ci.yml` を戻す場合は、手動編集で `workflow_dispatch:` を必ず残す。

### 不備 4：手順 4「現状文書への記録先」の版ズレ
- 既存記載は「現状文書 v10 第 8 節」を参照しているが、`worldcraft` の `origin/main` には `docs/handoff/2026-12-18_current-state-v12.md` まで進んでいる。2027-01-02 実施時はその時点の最新版現状文書に記録する。

---

## 4. 改訂版：年始 CI 最小限復旧手順（2027-01-01/02 用・推奨案）

1. **ローカル CI パリティ確認（Actions 不使用）**
   - `node C:\dev\relay\tools\ci-parity\ci-parity.mjs --ref origin/main` を実行し、終了コード 0（`gap 0`）を確認する。
2. **Actions 無料枠のリセット確認**
   - GitHub Web UI（`Settings` → `Billing and plans`）で無料枠リセットを目視確認する（CLI で見る場合は `gh auth refresh -h github.com -s user` 後に `gh api /users/ughirose/settings/billing/actions`）。
3. **枠回復の実疎通（PR マージ前に 1 回だけ）**
   - すでに `workflow_dispatch:` を持つ `worldcraft` の `typecheck-refs.yml` を手動実行（`gh workflow run typecheck-refs.yml --repo ughirose/worldcraft --ref main` または Web UI）。
   - `gh run list --repo ughirose/worldcraft -L 1 --json databaseId,status,conclusion,createdAt` で新規 run の ID を取り、`gh run view <id> --repo ughirose/worldcraft --json status,conclusion,jobs` でジョブ開始・`success` を確認する（失敗時は `gh api repos/ughirose/worldcraft/check-runs/<job_id>/annotations --jq '.[].message'` で課金エラー有無を確認）。
4. **最小ワークフローのトリガー復元（専用 worktree、起点 `origin/main`、`git revert` 禁止）**
   - `worldcraft`:
     - `git checkout a63fa609~1 -- .github/workflows/typecheck-refs.yml`
     - PyYAML で `on` に `push`（`branches: [main]`, `paths-ignore` 3 件）と `workflow_dispatch` があることを確認。
     - PR 化・マージ（`.github/workflows/**` は `paths-ignore` のためマージだけでは起動しない）。
     - マージ後に `typecheck-refs.yml` を `workflow_dispatch` で 1 回手動実行し `success` を確認。
   - `kasane`（DEC-061 凍結継続なら `workflow_dispatch` のまま据え置き可；再開する場合）：
     - `git checkout 97e5cc0~1 -- .github/workflows/ci.yml` の後、**`workflow_dispatch:` を追記**して PyYAML 検証。
     - PR 化・マージ後、`workflow_dispatch` で 1 回手動実行し `success` を確認。
   - `nishiki` / `personal-erp`: `push: [main]` が既に残っているためトリガー変更不要。
   - `usir`: 稼働中のため変更不要。
5. **読み替え失効と完了記録**
   - `worldcraft` の最新版現状文書、`docs/handoff/2026-12-17_ci-pause.md`、および Plane `DEV-36` に復旧完了と「段B 読み替えの失効」を記録する。

---

## 5. ローカル実測結果

### 5.1 ワークフロー復元・`git revert` 検証（別 worktree、Actions 不使用）

| リポ（起点コミット） | 検証操作 | 終了コード | 実測結果 |
|---|---|---|---|
| `worldcraft`（`8bafd926`） | `git revert --no-commit a63fa609` | 0 | **不適**：5 ファイル変更（`2026-12-17_ci_pause_v1.md` と `ci-pause.md` が削除される） |
| `worldcraft`（`8bafd926`） | `git checkout a63fa609~1 -- .github/workflows/typecheck-refs.yml` + PyYAML | 0 | **適切**：1 ファイルのみ復元、`on` に `push`（`main` + `paths-ignore` 3 件）と `workflow_dispatch` を確認 |
| `kasane`（`cef36e4`） | `git revert --no-commit 97e5cc0` | 0 | **不適**：3 ファイル変更（一時停止レポートと引継ぎ台帳が削除される） |
| `kasane`（`cef36e4`） | `git checkout 97e5cc0~1 -- .github/workflows/ci.yml` + PyYAML | 0 | **要注意**：1 ファイルのみ復元だが `workflow_dispatch` が消失（手動追記が必須） |

### 5.2 `usir` 最小 CI（`.github/workflows/ci.yml`）ローカル実測

専用 worktree（`docs/ci-rehearsal-v1`、起点 `origin/main` `28e341d`、Node `v24.19.0`、pnpm `12.8.1`、uv `0.12.22`、Python `3.12.10`）：

| 手順 | コマンド | 終了コード | 所要時間 | 出力バイト数 |
|---|---|---:|---:|---:|
| Install | `pnpm install --frozen-lockfile --config.strict-dep-builds=false` | 0 | 3.5 秒 | 1,778 B |
| Build | `pnpm -r run build` | 0 | 4.4 秒 | 582 B |
| Python env | `uv sync --locked --project python` | 0 | 6.5 秒 | 3,008 B |
| Test | `USIR_SKIP_LATENCY=1 pnpm test` | 0 | 8.1 秒 | 15,692 B |

- テスト内訳：`39 passed (39)` files、`438 passed | 1 skipped (439)` tests（1 skipped は `USIR_SKIP_LATENCY=1` による仕様通りのスキップ）。

### 5.3 ローカル CI パリティ再確認

- `node C:\dev\relay\tools\ci-parity\ci-parity.mjs --ref origin/main`：終了コード 0。
- `nishiki` / `kasane` / `worldcraft` / `plotailor` / `usir` の全ワークフローで `gap 0`（`usir` は `ci.yml` 4/4 covered、`ci-heavy.yml` 7/7 covered）。

---

## 6. 死角・限界・未検証（客観監査）

1. **Actions 実環境は未検証（制約による未検証）**：
   - GitHub Actions を使用しない条件のため、`ubuntu-latest` ランナー上での実行、`paths-ignore` の実動作、および 2027-01-01 の正確な請求サイクルリセット時刻（UTC/JST 差）は未検証。
2. **OS 差の未検証**：
   - `usir` の実測は Windows 11 ローカル環境。Ubuntu ランナー固有のパス区切り・改行コード・権限差は検証していない。
3. **本リハーサルで再実行していない範囲**：
   - `usir` の `ci-heavy.yml`（Python pytest）、および `worldcraft` / `kasane` / `nishiki` / `personal-erp` の実ビルド・テスト本体は本リハーサルでは再実行していない（`worldcraft` と `nishiki` は 2026-12-22 の DEV-46 で実測済み）。
4. **誤爆（False Positive）と取りこぼし（False Negative）**：
   - **誤爆**：`git revert` は競合なく終了コード 0 で完了するため、差分を目視しないとレポート削除を見落とす危険があった（今回実測で検出）。また `ci-parity.mjs` は簡易 YAML パーサであり、`if:` 条件や `paths-ignore` の記述ミスは検知しない。
   - **取りこぼし**：`personal-erp` は `relay` の `repos.yaml` 管理外のため `ci-parity.mjs` の対象に含まれておらず、ローカル CI パリティは未検証のまま残っている。
