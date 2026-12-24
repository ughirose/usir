# Windows PC 30分再構築 実測回収レポート v3 (2026-12-25)

Plane: `DEV-127`（`[常用の床-17]PC再構築実測の回収 v3`、`DEV-118` フォローアップ） / ブランチ: `feat/pc-rebuild-30m-v3` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル実測のみ）

## 結論
1. **v2（`DEV-118`）の自己監査で未回収だった Phase 1 実バイナリ取得を `winget download` で非破壊・全数実測した**:
   - 既存開発機の導入済みツールを上書きせず、`manifest.json` 記載の全6パッケージ（必須5＋任意1）を `winget download --exact --source winget` で一時ディレクトリへ実取得し、実サイズと所要時間を回収した。
   - **全6件合計 `409.03 MiB`（`428,895,109 bytes` / 10進 `428.90 MB`）を `28.17s`（6/6 exit 0）で取得**。うち必須5件は **`159.31 MiB` / `21.06s`**、任意の VS Code 単体が **`249.72 MiB`（全体の 61.1%）/ `7.03s`** を占めることが実測で確定した。
   - 実ファイル名から、`GitHub.cli` と `OpenJS.NodeJS.24` の2件が **`Machine_X64_wix`（システム全体 MSI、UAC 昇格要因）** であり、残る4件（Git / Python / VS Code / uv）が User スコープまたは Portable であることが確定した。
2. **v2 自己監査で指摘されたスクリプト側の死角2件を修正し、回帰テストを 6 件 → 8 件へ拡充した**:
   - **Phase 1 旧バージョン混在取りこぼしの修正**: `rebuild_pc.ps1` に `Parse-SemVer` / `Test-VersionBounds` / `Get-ToolVersionLine` を実装し、コマンドが存在しても `manifest.json` の `min_version` / `max_version_exclusive` を満たさない場合は `[WARN] ... out of bounds -> installing` として導入ステップへ進めるよう修正した（`pnpm` も同様）。
   - **Phase 0 直接 TCP 443 失敗時のプロキシ誤爆緩和**: `Test-TcpEndpoint`（`github.com:443`）が失敗した場合、`Test-HttpsEndpoint`（`.NET HttpWebRequest` の `HEAD https://github.com`、5秒タイムアウト、システム/環境プロキシ自動利用）へ自動フォールバックするよう修正した。
3. **修正後スクリプトで完全コールドキャッシュ隔離リハーサル＋冪等2回目再実行＋回帰テスト8件を完走した**:
   - **完全コールドキャッシュ隔離（Run 1）**: 新規 `gh repo clone`＋空キャッシュ隔離（`pnpm` 3,885 files / `63.59 MiB` + `uv` 6,768 files / `344.50 MiB` = 計 `408.09 MiB`）＋スモーク検証を **`31.98s`**（exit 0）で完走。
   - **冪等2回目再実行（Pass 2）**: **`13.89s`**（exit 0）。Phase 1 のバージョン実検査追加による増分は `+0.44s`（`0.16s → 0.60s`）に収まった。
   - **実測済み自動転送・構築・検証の合算**: Phase 1 全6件 DL（`28.17s` / `409.03 MiB`）＋ Phase 0〜5 コールドリハーサル（`31.98s` / `408.09 MiB`）＝ **計 `60.15s`（総転送 `817.12 MiB`）**。30分（`1,800s`）予算に対し、未実測の残余（インストーラ展開＋UAC＋手動OAuth＋`DEV-96` 復元）向けに **`1,739.85s`（約29分）の実効マージン** があることを確認した。

## Phase 1 非破壊 `winget download` 全6パッケージ実測

| パッケージ ID | 区分 | 実ファイル名（種別） | 実サイズ (MiB) | 実サイズ (Bytes) | 所要時間 | exit |
|---|---|---|---:|---:|---:|---:|
| `Git.Git` | 必須 | `Git_2.56.1.2_User_X64_inno_en-US.exe` (User Inno) | 71.76 | 75,244,576 | 6.30s | 0 |
| `GitHub.cli` | 必須 | `GitHub CLI_2.108.0_Machine_X64_wix_en-US.msi` (Machine MSI) | 14.94 | 15,667,200 | 3.95s | 0 |
| `OpenJS.NodeJS.24` | 必須 | `Node.js 24_24.22.3_Machine_X64_wix_en-US.msi` (Machine MSI) | 31.81 | 33,357,824 | 3.59s | 0 |
| `Python.Python.3.12` | 必須 | `Python 3.12_3.12.10_User_X64_burn_en-US.exe` (User Burn) | 25.72 | 26,964,224 | 3.38s | 0 |
| `astral-sh.uv` | 必須 | `uv_0.14.0_X64_portable_en-US.zip` (Portable ZIP) | 15.08 | 15,809,813 | 3.84s | 0 |
| `Microsoft.VisualStudioCode` | 任意 | `Microsoft Visual Studio Code_1.151.1_User_X64_inno_en-US.exe` (User Inno) | 249.72 | 261,851,472 | 7.03s | 0 |
| **必須5件計** | 必須 | — | **159.31** | **167,043,637** | **21.06s** | **5/5** |
| **全6件計** | 全件 | — | **409.03** | **428,895,109** | **28.17s** | **6/6** |

## 修正後スクリプト実測リハーサル結果（全数計上・Actions 不使用）

| 実行条件 | Phase 0 (Preflight) | Phase 1 (Toolchain) | Phase 2 (Auth) | Phase 3 (Repo) | Phase 4 (Deps) | Phase 5 (Verify+Smoke) | 合計 | 終了コード / 補足 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Run 1（`pnpm` + `uv` 完全コールド） | 0.054s | 0.596s | 0.369s | 3.930s | 13.881s | 13.128s | **31.98s** | exit 0（`pnpm` 3,885 files / `63.59 MiB`, `uv` 6,768 files / `344.50 MiB`） |
| Pass 2（冪等2回目再実行） | 0.057s | 0.754s | 0.387s | 0.676s | 0.142s | 11.854s | **13.89s** | exit 0（バージョン実検査・fetch・Verify+Smoke 全通） |
| 自動回帰テスト（`pytest`） | — | — | — | — | — | — | **11.10s** | `8 passed`（`tests/test_pc_rebuild.py`、exit 0） |

## 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 採用理由 |
|---|---|---|
| Plane チケット | `DEV` に新規チケット `DEV-127`（`[常用の床-17]PC再構築実測の回収 v3`）を起票 | `DEV-118` は v2 で `Done` 済みであり、依頼の「Plane起票」に沿って v3 回収を独立追跡・完了管理するため。 |
| Phase 1 非破壊実測方式 | `winget download --exact --source winget --skip-dependencies` を一時ディレクトリへ実行し直後に削除 | 既存PCの稼働中ツール（Node/Python/Git等）を破壊・上書きせずに実インストーラの転送量・所要時間・インストーラ種別を物理実測できるため。 |
| Phase 0 プロキシ対応 | 直接 `tcp://github.com:443` を一次検査（0.05s）とし、失敗時のみ `HttpWebRequest HEAD https://github.com` へフォールバック | 通常回線での高速性を維持しつつ、企業プロキシ環境での誤爆（偽失敗）を回避できるため。 |
| 出力バイト数制限と作業分離 | コマンド出力を 2,000〜3,500 文字上限で切り詰め、別 worktree（`scratch/wt-pc-rebuild-v3`）で作業し完了後削除 | 依頼のバイト数制限・Actions不使用（`[skip ci]`）・worktree 後片付け規律を満たすため。 |

## 変更ファイル
- `scripts/pc_rebuild/rebuild_pc.ps1`（Phase 1 バージョン境界検査・`pnpm` バージョン検査・Phase 0 HTTPS/プロキシフォールバック）
- `python/tests/test_pc_rebuild.py`（Phase 1 バージョン境界外検知テスト・Phase 0 `-SkipNetworkCheck` テストを追加し計8件）
- `docs/runbooks/pc_rebuild_30m.md`（Phase 1 非破壊 `winget download` 実測手順および v3 改修仕様を追記）
- `docs/reports/2026-12-25_pc_rebuild_v3.md`（本レポート）

## 自己監査（死角・誤爆・取りこぼし・物理的事実との乖離）
1. **誤爆（False Positive）**:
   - `Test-HttpsEndpoint` は HTTP ステータス `200..499` を到達可能とみなす。キャプティブポータルや認証必須プロキシが `407 Proxy Authentication Required` やログイン画面 `200` を返した場合、Phase 0 を通過し後続の `winget` / `gh` で失敗する可能性がある（Phase 0 で偽陽性になる余地は残るが、真のオフライン時はタイムアウト/名前解決失敗で停止する）。
2. **取りこぼし（False Negative）**:
   - Phase 1 のバージョン境界外検知後、本実行では `winget install --id <id> --exact ...` を呼ぶ。既存ツールが `winget` 以外（手動インストーラ等）で導入されていた場合や、同一メジャー系統の別パッケージが既に `PATH` 優先順で先にある場合、新規導入後も現在のシェル `PATH` 上では旧バイナリが解決され続け、PowerShell 再起動または旧版アンインストールが必要になるケースは残る。
3. **物理的事実との乖離**:
   - 本レポートの `60.15s`（`817.12 MiB`）は高速固定回線下での **ダウンロード＋リポジトリ構築＋依存構築＋検証** の実測値であり、クリーン Windows 初期化機における **MSI/EXE 展開・レジストリ登録・`Machine_X64_wix` 2件の UAC 承認・`npm install -g pnpm@12.8.1`・Phase 2 ブラウザ対話 OAuth・`DEV-96` 世代バックアップ復元** の所要時間は含まない。これらは既存機上では非破壊実測できないため、30分予算（`1,800s`）との差額（`1,739.85s`）の中で消化する設計として明確に分離計上した。
