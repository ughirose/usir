# Windows PC 30分再構築 Runbook（DEV-97）

初期化直後の Windows 10/11 マシンから、`ughirose/usir` の開発・テスト・日常運用（ビューア編集・台帳検証・Plane/Drive 連携）を **30分（1,800秒）以内** に復旧するための標準手順書。

- 正本マニフェスト: `scripts/pc_rebuild/manifest.json`
- 自動再構築スクリプト: `scripts/pc_rebuild/rebuild_pc.ps1`
- 環境・到達検証スクリプト: `scripts/pc_rebuild/verify_pc_env.ps1`
- 対象シェル: Windows PowerShell 5.1 標準搭載（追加シェル導入不要）

---

## 1. 30分タイムバジェット配分

| フェーズ | 目安時間 | 累計 | 主な作業 | 自動化 |
|---|---:|---:|---|---|
| Phase 0: Preflight | 2分 (120s) | 2分 | PowerShell・`winget`・HTTPS疎通確認 | 自動 |
| Phase 1: Toolchain | 8分 (480s) | 10分 | `winget` で Git / gh / Node 24 / Python 3.12 / uv（任意 VS Code）導入 + `pnpm@12.8.1` + Git設定 | 自動 |
| Phase 2: Auth | 4分 (240s) | 14分 | `gh auth login` + `gh auth setup-git`、Google Drive / Plane / Antigravity / Claude Code の OAuth 再サインイン | 半自動（ブラウザ対話） |
| Phase 3: Repo & Backup | 3分 (180s) | 17分 | `gh repo clone ughirose/usir C:\dev\usir` + 世代バックアップ/台帳復元ポイント確認 | 自動＋手動復元 |
| Phase 4: Deps | 7分 (420s) | 24分 | `pnpm install --frozen-lockfile --config.strictDepBuilds=false` + `pnpm run build` + `uv sync --locked` | 自動 |
| Phase 5: Verify | 3分 (180s) | 27分 | `verify_pc_env.ps1 -RunSmokeTests` でバージョン・ロックファイル・TS/Python スモーク検証 | 自動 |
| バッファ | 3分 (180s) | **30分** | 回線揺らぎ・初回 `winget` ソース更新・UAC 承認の吸収 | — |

---

## 2. 最短実行手順（ブートストラップ）

### Step A: 初回ブートストラップ（まだリポジトリが手元にない状態）

PowerShell を開き、まず `Git` と `GitHub CLI` だけを入れてリポジトリを取得する（所要 2〜3分）：

```powershell
winget install --id Git.Git --exact --source winget --accept-package-agreements --accept-source-agreements --silent
winget install --id GitHub.cli --exact --source winget --accept-package-agreements --accept-source-agreements --silent
```

新しい PowerShell ウィンドウを開き直して `PATH` を反映し、認証とクローンを実行：

```powershell
gh auth login -p https -w
gh auth setup-git
New-Item -ItemType Directory -Force -Path C:\dev | Out-Null
gh repo clone ughirose/usir C:\dev\usir
```

### Step B: 再構築スクリプトの実行（ドライラン → 本実行）

```powershell
Set-Location C:\dev\usir

# 1. まずドライランで実行計画を確認（システム無変更）
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\rebuild_pc.ps1 -DryRun

# 2. 本実行（スモークテスト込み、所要目安 15〜22分）
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\rebuild_pc.ps1 -TargetDir C:\dev\usir -RunSmokeTests -JsonReportPath $env:TEMP\pc_rebuild_report.json
```

> **注意**: `winget` で `Node.js` や `Python` を新規導入した直後は、現在のシェルに `PATH` が反映されない場合がある。Phase 1 完了後に `node` / `uv` が見つからないエラーが出た場合は、PowerShell を開き直して同じコマンドを再実行する（冪等設計のため、導入済みパッケージは自動スキップされる）。

---

## 3. 手動 OAuth・データ復元チェックリスト（Phase 2 / Phase 3）

シークレット・OAuth トークン・個人データはセキュリティ上リポジトリに保存しない。以下をブラウザ対話で復旧する：

1. **GitHub CLI**: `gh auth login -p https -w` → `gh auth setup-git`
2. **Google Drive（`Claude-Sync`）**: Antigravity Plugins Manager または `gdrive` CLI の OAuth サインインを実施し、`Claude-Sync/inbox` へアクセスできることを確認。
3. **Plane**: Antigravity の Plane MCP OAuth 再認証を実施し、`yuji` ワークスペース（`DEV` / `LIFE`）へ接続できることを確認。
4. **任意ツール**:
   - Claude Code: 公式インストーラで導入後 `claude` でログイン
   - VS Code: `-SkipOptional` を外せば `winget` で自動導入（Settings Sync で拡張機能復元）
5. **世代バックアップ復元（DEV-96 連携）**:
   - ローカル専用データ（未プッシュ原稿・`characters.yaml`・`state_ledger.jsonl`・`negative_ledger.jsonl`）は外付け/クラウド世代バックアップから配置し、台帳整合性を検証する。

---

## 4. 到達確認（完了条件）

以下を実行し、`ok=True` かつ終了コード `0` を確認して再構築完了とする：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\verify_pc_env.ps1 -RepoPath C:\dev\usir -RunSmokeTests
```

検証項目：
- `winget`, `git` (>=2.40), `gh` (>=2.40), `node` (>=24 <25), `pnpm` (>=12 <13), `python` (>=3.11), `uv` (>=0.5)
- `git config --global core.longpaths` = `true`、`core.autocrlf` = `input`
- `gh auth status` = 認証済み
- `package.json` / `pnpm-lock.yaml` / `python/uv.lock` の存在、`packages/usir-core/dist/index.js`（TS ワークスペースビルド成果物）の存在
- `pnpm exec vitest run packages/usir-core/tests/usir-forge.test.ts`（TS↔Python 相互運用スモーク）および `uv run --locked pytest -q tests/test_pc_rebuild.py`（Python 検証テスト）の成功

---

## 5. トラブルシューティング

| 症状 | 原因 | 対処 |
|---|---|---|
| `winget` が認識されない | Windows 初期化直後で App Installer が古い | Microsoft Store で「アプリ インストーラー」を更新 |
| `pnpm` / `uv` が Phase 4 で見つからない | Phase 1 直後で `PATH` 未反映 | PowerShell を開き直して `rebuild_pc.ps1` を再実行（冪等） |
| `ExecutionPolicy` で `.ps1` が拒否される | Windows 既定の実行ポリシー | `powershell -ExecutionPolicy Bypass -File ...` で実行 |
| 30分予算を超過した | 低速回線・初回 `winget` ソース更新遅延 | `-SkipOptional` で VS Code 等を後回しにし、コア開発環境を優先復旧 |

---

## 6. 隔離コールドキャッシュ実測リハーサル手順（DEV-118）

既存PCのローカルキャッシュを使わずに Phase 0〜5 の実測再現を行う場合は、以下のようにキャッシュ先を一時空ディレクトリへ隔離して `rebuild_pc.ps1` を実行する：

```powershell
$env:pnpm_config_store_dir = "$env:TEMP\cold_pnpm_store"
$env:pnpm_config_cache_dir = "$env:TEMP\cold_pnpm_cache"
$env:UV_CACHE_DIR          = "$env:TEMP\cold_uv_cache"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc_rebuild\rebuild_pc.ps1 `
  -TargetDir "$env:TEMP\rehearsal_usir" -RunSmokeTests -JsonReportPath "$env:TEMP\rehearsal_report.json"
```

> **注意**: pnpm v12 では `npm_config_store_dir` ではなく `pnpm_config_store_dir` / `pnpm_config_cache_dir` を使用する。リハーサル完了後は一時ディレクトリを削除する。

### Phase 1 非破壊インストーラ実測（`winget download`・v3 追加）

既存PCの導入済みツールを上書きせずに Phase 1 の実ネットワーク取得サイズ・所要時間を実測する場合は、`winget download` を一時ディレクトリへ向けて実行し、計測後に削除する：

```powershell
winget download --id OpenJS.NodeJS.24 --exact --source winget -d "$env:TEMP\winget_dl" --accept-package-agreements --accept-source-agreements
```

- Phase 0 の疎通チェックは `tcp://github.com:443` が失敗した場合に自動で `HEAD https://github.com`（システム/環境プロキシ経由、`407 Proxy Authentication Required` は不可扱い）へフォールバックする。
- Phase 1 は既存コマンドの有無だけでなく `manifest.json` のバージョン境界（`min_version` / `max_version_exclusive`）を検査し、範囲外であれば導入ステップへ進む。
- Phase 4 は依存導入後に `pnpm run build` を自動実行し、再構築直後から全 TS テスト（`pnpm test`）が通る状態を作る（v4 追加）。
