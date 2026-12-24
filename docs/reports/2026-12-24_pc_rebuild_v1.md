# Windows PC 30分再構築手順・スクリプト整備レポート v1 (2026-12-24)

Plane: `DEV-97`（`[常用の床-17]PC再構築30分`） / ブランチ: `feat/pc-rebuild-30m-v1` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル検証のみ）

## 結論
1. **30分（1,800秒）以内で `ughirose/usir` 開発・運用環境を復旧できる手順書・正本マニフェスト・PowerShell スクリプト一式を整備した**:
   - **正本マニフェスト（`scripts/pc_rebuild/manifest.json`）**: 6フェーズ計 1,620秒（27分）＋バッファ 180秒（3分）＝ 1,800秒（30分）のタイムバジェット、`winget` 必須／任意パッケージ ID、`pnpm@12.8.1`、Git グローバル設定（`core.longpaths=true`, `core.autocrlf=input`）、スモークテスト定義を単一正本（SSOT）として宣言。
   - **再構築オーケストレータ（`scripts/pc_rebuild/rebuild_pc.ps1`）**: Windows 10/11 標準の Windows PowerShell 5.1+ で追加シェル導入なしに動作する冪等スクリプト。`-DryRun`・`-SkipOptional`・`-SkipAuth`・`-SkipClone`・`-SkipDeps`・`-SkipVerify`・`-RunSmokeTests`・`-JsonReportPath` を備え、フェーズ別実測時間と 1,800秒予算の合否を JSON 出力する。
   - **環境・到達検証スクリプト（`scripts/pc_rebuild/verify_pc_env.ps1`）**: `manifest.json` のバージョン制約（`node >=24 <25`, `pnpm >=12 <13`, `python >=3.11` 等）・Git 設定・`gh auth status`・ロックファイル・TS↔Python 相互運用および Python 回帰スモークを検証し、終了コード 0/1 と BOM なし UTF-8 JSON を返す。
   - **手順書（`docs/runbooks/pc_rebuild_30m.md`）**: 初期化直後のブートストラップから、OAuth 手動再認証（GitHub / Google Drive / Plane / Claude Code）、世代バックアップ復元ポイント（`DEV-96` 連携）、トラブルシューティングまでを 30分予算に沿って整理。
   - **自動検証テスト（`python/tests/test_pc_rebuild.py`）**: `manifest.json` と `package.json` / `python/pyproject.toml` のバージョン整合性（ドリフト検知）、PowerShell 構文解析、`-DryRun` 実行、実機 `verify_pc_env.ps1` 正常系、および不正バージョン制約による異常系失敗（形骸化防止）の 5 テストを追加。
2. **別 worktree での実機検証により 5 件の実環境トラップを検出し修正した**:
   - PowerShell 5.1 の `param(...)` 既定値内で `$PSScriptRoot` が空になる仕様を本体内解決へ修正。
   - `& gh auth status 2>&1 | Select-Object -First 3` が上流パイプラインを早期終了させ `$LASTEXITCODE` を汚染する挙動を配列一括回収へ修正。
   - PowerShell 5.1 の `Set-Content -Encoding UTF8` が UTF-8 BOM を付与し Python `json.loads` を壊す問題を `[System.IO.File]::WriteAllText(..., UTF8Encoding($false))` へ修正。
   - クリーン worktree での `pnpm@12.8.1` 初回導入時に `esbuild@0.21.5` のビルドスクリプト拒否で停止する挙動を `--config.strictDepBuilds=false` で解消。
   - `pnpm test:core` 実行時の cwd（`packages/usir-core`）により `tests/usir-forge.test.ts` の `python/.venv` 相対参照が失敗する事象を確認し、スモーク検証をリポジトリルート実行の `pnpm exec vitest run packages/usir-core/tests/usir-forge.test.ts` へ切替えて TS↔Python 相互運用を実測通過させた。

## 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 採用理由 |
|---|---|---|
| Plane チケットの扱い | 既存の `DEV-97`（`[常用の床-17]PC再構築30分`）を更新・進行・完了記録に使用 | `DEV` プロジェクトに同一スコープの未着手チケット（`Inbox`）が既に存在したため、重複起票を避けロードマップ上の正規チケットを消化する方が台帳の一貫性が高い。 |
| パッケージ管理ツール | Windows 標準の `winget` + `npm`（`pnpm@12.8.1`）+ `uv` | Chocolatey や Scoop の追加ブートストラップ工程・管理者権限トラブルを省き、初期化直後の Windows から最小手数・最短時間で `package.json` / `uv.lock` の厳格バージョンを再現できる。 |
| スクリプト実装言語 | Windows PowerShell 5.1 互換（`.ps1`） | Windows 10/11 に標準搭載されており、PowerShell 7 や Python の先行導入なしに初回ブートストラップ直後から実行できる。 |
| 認証・シークレット復旧 | 対話型 OAuth（`gh auth login`・ブラウザサインイン）を手動フェーズとして分離 | トークン・資格情報のハードコードやリポジトリ混入を物理的に防ぎつつ、4分枠内で安全に GitHub / Google Drive / Plane の認証を復旧できる。 |
| バージョン定義の管理 | `scripts/pc_rebuild/manifest.json` を SSOT とし、`pytest` で `package.json` / `pyproject.toml` との一致を機械検証 | 手順書とスクリプトのバージョン乖離（例: Node 24 や pnpm 12.8.1 の更新漏れ）を自動検知できる。 |
| 検証アプローチ | 既存PCを破壊しない別 worktree での `-DryRun` + 依存同期実測 + 実機 `verify_pc_env.ps1 -RunSmokeTests` + 異常系テスト | 実機環境のツール破壊を避けつつ、ロックファイル導入・TS↔Python スモーク・バージョン判定の異常系動作を実測で裏付けられる。 |

## 30分タイムバジェットと実測検証（別 worktree・Actions 不使用）

| フェーズ / 検証対象 | 予算 | 実測コマンド / 内容 | 実測結果 |
|---|---:|---|---|
| Phase 0: Preflight | 120s | `rebuild_pc.ps1 -DryRun`（全6フェーズ計画＋JSON出力） | 全体 `0.61s`（exit 0、6/6 ok） |
| Phase 1: Toolchain | 480s | `verify_pc_env.ps1` ツール・Git設定確認（`winget/git/gh/node/python/uv/code/pnpm`） | 全必須 11/11 PASS（`1.76s`、exit 0） |
| Phase 2: Auth | 240s | `gh auth status`（`verify_pc_env.ps1` 内） | `PASS`（`ughirose` keyring 認証確認） |
| Phase 3: Repo | 180s | `git worktree add` + ロックファイル検査（`package.json`, `pnpm-lock.yaml`, `python/uv.lock`） | `PASS`（全3ファイル検出） |
| Phase 4: Deps | 420s | クリーン worktree で `uv sync --locked` / `pnpm install --frozen-lockfile --config.strictDepBuilds=false` | `uv` 初回 `.venv` 構築 32 pkg `2.13s`（2回目 `0.05s`）、`pnpm` `0.22s`（ローカルストア利用時、exit 0） |
| Phase 5: Verify | 180s | `verify_pc_env.ps1 -RepoPath <wt> -RunSmokeTests` | `ok=True`, `required=13/13`, `elapsed=10.59s`（`smoke:ts_py_interop=4.36s`, `smoke:py_rebuild=4.93s`, exit 0） |
| 自動テストスイート | — | `uv run --locked pytest -q --tb=short tests/test_pc_rebuild.py` | `5 passed in 4.14s`（exit 0） |
| **合計（バッファ込）** | **1,800s (30m)** | 名目計 1,620s（27m）＋バッファ 180s（3m） | ローカルキャッシュ併用時の Phase 4–5 実測計 `12.94s` |

## 変更ファイル
- `scripts/pc_rebuild/manifest.json`（新規: ツール・バージョン・Git設定・30分予算の SSOT マニフェスト）
- `scripts/pc_rebuild/rebuild_pc.ps1`（新規: 6フェーズ冪等再構築オーケストレータ、`-DryRun` / JSON レポート対応）
- `scripts/pc_rebuild/verify_pc_env.ps1`（新規: 読取専用の環境・認証・ロックファイル・スモーク検証スクリプト）
- `docs/runbooks/pc_rebuild_30m.md`（新規: 30分再構築 Runbook・OAuth 手動復旧・トラブルシューティング）
- `python/tests/test_pc_rebuild.py`（新規: マニフェスト整合性・PS構文・DryRun・正常系/異常系検証の 5 テスト）
- `docs/reports/2026-12-24_pc_rebuild_v1.md`（本レポート）

## 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - `verify_pc_env.ps1` の `Parse-SemVer` は各コマンドの `--version` 1行目から最初の `major.minor(.patch)` を正規表現抽出する。将来 CLI の出力形式が変わり先頭に日付や別バージョンが入ると誤判定する可能性がある。
   - `rebuild_pc.ps1` の Phase 1 はコマンド存在のみ（`Get-Command`）で既存導入済みとみなすため、古い Node（例: Node 20）が既に入っている環境では `winget install` がスキップされ、Phase 5 の `verify_pc_env.ps1` で初めてバージョン不一致が検出される（安全側で止まるが自動アップグレードは行わない）。
2. **取りこぼし（False Negative）**:
   - 本検証は既存開発機上の別 worktree で実施しており、**完全に初期化されたクリーン Windows（ツール未導入・キャッシュ空）での end-to-end 通し実測は未実施**である。初回 `winget` ダウンロード・`node_modules` / PyPI コールドダウンロード時間（目安 10〜18分）は回線帯域に依存する。
   - Google Drive Desktop・Antigravity・Plane MCP・Claude Code のプラグイン/OAuth 設定、および `DEV-96` 側の世代バックアップデータ復元は手動チェックリストに留まっており、完全自動復旧ではない。
   - ローカル GPU/CUDA ドライバ、IME ユーザー辞書、個人用フォント等の環境設定は 30分コア開発復旧のスコープ外としている。
3. **物理的事実との乖離**:
   - 今回の Phase 4 実測（`uv 2.13s`, `pnpm 0.22s`）はローカルパッケージキャッシュが効いた状態での計測値であり、完全コールドキャッシュ・低速回線（10Mbps 未満）や企業プロキシ配下、あるいは `winget` 初回ソースインデックス更新が詰まった場合は 30分（1,800秒）を超過し得る。その場合は `-SkipOptional` で任意パッケージを除外し、コア開発環境を優先復旧する運用を Runbook に明記した。
