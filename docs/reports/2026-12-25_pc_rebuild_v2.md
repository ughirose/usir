# Windows PC 30分再構築 実測リハーサルレポート v2 (2026-12-25)

Plane: `DEV-118`（`[常用の床-17]PC再構築30分 実測リハーサル v2`、`DEV-97` フォローアップ） / ブランチ: `feat/pc-rebuild-30m-v2` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル実測のみ）

## 結論
1. **非 DryRun・隔離コールドキャッシュ条件で `rebuild_pc.ps1` の全6フェーズ通し実測リハーサルを完走した**:
   - **真のコールドキャッシュ実測（Run 2）**: `pnpm_config_store_dir`・`pnpm_config_cache_dir`・`UV_CACHE_DIR` をすべて空ディレクトリへ隔離し、新規クローン先に対して `rebuild_pc.ps1 -RunSmokeTests` を本実行した。`pnpm`（3,885ファイル / 66.68 MB）と `uv`（6,768ファイル / 361.24 MB）計 **427.92 MB（408.1 MiB）** の依存をゼロから取得し、新規 `gh repo clone`（3.89s）＋依存構築（13.06s）＋スモーク検証（11.76s）を含め **合計 `29.29s`**（30分 = 1,800s 予算内、exit 0）で完走した。
   - **`winget` マニフェストID実在検証**: `manifest.json` 記載の全6パッケージ（`Git.Git`, `GitHub.cli`, `OpenJS.NodeJS.24`, `Python.Python.3.12`, `astral-sh.uv`, `Microsoft.VisualStudioCode`）に対し `winget show --id <id> --exact --source winget` を実測し、全6件が実在・解決可能（0.35s〜1.48s、exit 0）であることを確認した。
   - **冪等2回目再実行（Pass 2）**: 既存リポジトリ＋構築済み依存に対する2回目実行は **`8.96s`**（Phase 3 `git fetch` 0.85s、Phase 4 0.15s、Phase 5 検証+スモーク 7.37s、exit 0）で完走し、冪等性を実証した。
2. **実測リハーサルで v1 スクリプトの実運用上の不具合 4 件を検出し修正・回帰テストを追加した**:
   - **Phase 0 HTTPS 疎通チェックの形骸化**: `-DryRun` 表示のみで本実行時は疎通未検証だったため、`[System.Net.Sockets.TcpClient]`（5秒タイムアウト）による `github.com:443` 実接続チェックと `-SkipNetworkCheck` オプションを実装。
   - **Phase 5 検証ログの完全握りつぶし＋裸戻り値漏れ**: `Invoke-StepCommand ... | Out-Null` により `verify_pc_env.ps1` の `[PASS]/[FAIL]` 出力が全消去され、`Run-Phase` 内の `return "hydrated"` 等が stdout に漏れていたため、`Invoke-StepCommand` を void 化し出力を透過させた。
   - **PowerShell 5.1 の `ErrorActionPreference="Stop"` 下での stderr 誤爆**: `gh repo clone` 等の正常な進捗 stderr がリダイレクト時に `NativeCommandError` となる挙動を、`Invoke-StepCommand` 内での一時 `"Continue"` 切替え＋`$LASTEXITCODE` 明示判定で解消。
   - **スモークテスト失敗時の診断欠落**: `verify_pc_env.ps1` の `vitest` / `pytest` 出力が `$null` 破棄されていたため、失敗時に末尾3行を `detail` へ記録するよう修正。

## 実測リハーサル結果（全数計上・Actions 不使用）

| 実行条件 | Phase 0 (Preflight) | Phase 1 (Toolchain) | Phase 2 (Auth) | Phase 3 (Repo) | Phase 4 (Deps) | Phase 5 (Verify+Smoke) | 合計 | 終了コード / 補足 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Run 1（`uv` のみコールド） | 0.02s | 0.16s | 0.40s | 3.59s | 8.43s | 12.63s | **25.24s** | exit 0（`npm_config_store_dir` が pnpm 12 で無効と判明：`PNPM_STORE=0`, `UV_CACHE=6,768`） |
| Run 2（`pnpm` + `uv` 完全コールド） | 0.02s | 0.16s | 0.39s | 3.89s | 13.06s | 11.76s | **29.29s** | exit 0（`PNPM_STORE=3,885 files / 66.68 MB`, `UV_CACHE=6,768 files / 361.24 MB`） |
| Pass 2（修正後・冪等2回目再実行） | 0.05s | 0.17s | 0.36s | 0.85s | 0.15s | 7.37s | **8.96s** | exit 0（`github.com:443` 0.03s、Verify 13/13 PASS、`ts_py_interop=1.75s`, `py_rebuild=4.49s`） |
| `winget show` 全6件ID解決 | — | 0.35〜1.48s/件 | — | — | — | — | **3.31s** | 6/6 実在確認（`Git 2.56.1.2`, `gh 2.108.0`, `Node 24.22.3`, `Python 3.12.10`, `uv 0.14.0`, `VSCode 1.151.1`） |
| 自動回帰テスト（`pytest`） | — | — | — | — | — | — | **6.12s** | `6 passed`（`tests/test_pc_rebuild.py`、exit 0） |

## 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 採用理由 |
|---|---|---|
| Plane チケット | `DEV` に新規チケット `DEV-118`（`[常用の床-17]PC再構築30分 実測リハーサル v2`）を起票 | `DEV-97` は v1 整備で `Done` 済みであり、依頼の「Plane起票」に沿って実測リハーサル v2 を独立追跡・完了管理するため。 |
| コールドキャッシュ隔離方式 | `pnpm_config_store_dir` / `pnpm_config_cache_dir` / `UV_CACHE_DIR` を一時空ディレクトリへ指定 | 既存PCのキャッシュを破壊せずにパッケージ取得を完全にゼロから再現できる。Run 1 で `npm_config_store_dir` が pnpm v12 で無視される事実を実測検出し、Run 2 で修正した。 |
| Phase 0 疎通チェック実装 | `Test-NetConnection` ではなく `.NET TcpClient`（5秒タイムアウト）を採用 | PowerShell 5.1 の `Test-NetConnection` はプログレス出力ノイズと遅延が大きいため、`TcpClient` で高速（実測 0.03s）・確定タイムアウトにした。 |
| 作業分離と後片付け | `scratch/wt-pc-rebuild-v2` で作業し、PRマージ後に一時ディレクトリと worktree を完全削除 | `phase2/gold-audit` の作業ツリーを汚染せず、後片付け規律を満たすため。 |

## 変更ファイル
- `scripts/pc_rebuild/rebuild_pc.ps1`（Phase 0 実TCP疎通チェック・`-SkipNetworkCheck`・`Invoke-StepCommand` 出力透過と stderr 誤爆防止・裸戻り値排除）
- `scripts/pc_rebuild/verify_pc_env.ps1`（スモークテスト失敗時の末尾3行エラー出力保持）
- `python/tests/test_pc_rebuild.py`（裸戻り値非混入検証・Phase 0 実疎通＋Phase 5 出力透過の本実行回帰テストを追加し計6件へ拡充）
- `docs/runbooks/pc_rebuild_30m.md`（隔離コールドキャッシュ実測リハーサル手順と pnpm v12 環境変数注記を追記）
- `docs/reports/2026-12-25_pc_rebuild_v2.md`（本レポート）

## 自己監査（死角・誤爆・取りこぼし・物理的事実との乖離）
1. **誤爆（False Positive）**:
   - `Test-TcpEndpoint` は `github.com:443` への TCP 接続のみを検証する。企業プロキシ必須環境（直接 443 接続不可・HTTP CONNECT 経由のみ可）では実際には通信可能でも Phase 0 で失敗する可能性があるため、回避策として `-SkipNetworkCheck` を設けた。
2. **取りこぼし（False Negative）**:
   - 本リハーサルはツール導入済みの既存開発機上で実施したため、**Phase 1 の `winget install` によるインストーラ本体ダウンロード・展開時間**（Git / gh / Node 24 / Python 3.12 / uv / VS Code 計約 350〜500 MB＋MSI/EXE展開）および **Phase 2 のブラウザ対話 OAuth 所要時間** は実測対象外である。また、Phase 1 で既存導入済みの旧バージョン（例: Node 20）はスキップされ、Phase 5 の `verify_pc_env.ps1` で初めて不一致停止する仕様は v1 から変わっていない。
3. **物理的事実との乖離**:
   - Run 2 の合計 `29.29s` は高速固定回線下での Phase 3〜5 実測値であり、30分（1,800s）全体の実時間ではない。クリーン Windows 初期化機ではこれに Phase 1（予算 480s）と Phase 2 手動 OAuth（予算 240s）および `DEV-96` 世代バックアップ復元が加算される。ただし、最も変動が大きい Phase 3〜5 の完全コールドキャッシュ取得（427.92 MB）が `28.71s`（予算 780s の 3.7%）で収まったことから、高速回線環境では 30分予算に対して十分な物理的マージンがあることを確認した。
