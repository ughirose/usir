# 依存固定とローカル／CIパリティ診断 v1 (2026-12-23)

Plane: `DEV-71` / ブランチ: `feat/parity-diag-v1` / GitHub Actions: 不使用（`[skip ci]`、ローカル検証のみ）

## 結論
1. **依存・ツールチェーン固定を追加**:
   - `.node-version`（`24`）および `python/.python-version`（`3.12`）を新設し、`.github/workflows/ci.yml`・`ci-heavy.yml` と同一メジャー／マイナーに固定した。
   - ルート `package.json` に `"packageManager": "pnpm@12.8.1"`・`"engines": { "node": ">=24 <25", "pnpm": ">=12 <13" }` を追記し、`scripts.test:py` および `scripts/harness.py` の `uv run` を `--locked` 強制へ統一した。
   - 導入前、`uv lock --check --project python` はローカルで **CPython 3.14.9** を拾って解決していた（CI は `3.12`）。`python/.python-version` 追加後、即座に **CPython 3.12.10** で解決・`.venv` 構築されることを確認した。
2. **環境差診断コマンド 1 発を実装**:
   - `scripts/parity_diag.py`（Python 標準ライブラリのみ、`pnpm install` / `uv sync` 前でも動作）と `package.json` スクリプト `pnpm run diag:parity` を追加。
   - 1 コマンドで Node / pnpm / Python バージョン、`.github/workflows/ci*.yml` との整合、`pnpm-lock.yaml` 全ワークスペース整合、`uv lock --check --offline`、`node_modules` / `packages/*/dist` / `python/.venv`（`pyvenv.cfg` のマイナー一致含む）、`--locked` 徹底、OS・`USIR_SKIP_LATENCY`・`data/`・git 履歴深度差を診断する（`--json`・`--strict` 対応）。

## 変更ファイル
- `.node-version`（新規）
- `python/.python-version`（新規）
- `package.json`（`packageManager`, `engines`, `test:py --locked`, `diag:parity`）
- `pnpm-lock.yaml`（`packageManager: pnpm@12.8.1` に伴う pnpm 12 の `packageManagerDependencies` ロック追記）
- `scripts/harness.py`（`uv run --locked pytest`）
- `scripts/parity_diag.py`（新規: 1 発パリティ診断 CLI）
- `python/tests/test_parity_diag.py`（新規: 単体テスト 4 件）
- `docs/reports/2026-12-23_parity_diag_v1.md`（本レポート）

## 実測検証（別 worktree・Actions 不使用）

| 検証対象 | コマンド | 結果 |
|---|---|---|
| 新規 worktree（セットアップ前） | `python scripts/parity_diag.py` | `PASS=7 WARN=3 FAIL=0 INFO=3`（`node_modules` / `dist` / `.venv` 未生成を検出し、CI 同一手順を提示。`uv.lock` は CPython 3.12.10 で検証） |
| 既存ワークスペース（`c:\dev\usir`, 未導入） | `python scripts/parity_diag.py --repo-root c:\dev\usir` | `PASS=6 WARN=0 FAIL=4 INFO=3`（exit 1: `.node-version` / `packageManager` / `python/.python-version` / `--locked` 欠落をすべて検出） |
| ロック導入セットアップ（CI 手順再現） | `pnpm install --frozen-lockfile --config.strict-dep-builds=false` → `pnpm -r run build` → `uv sync --locked --project python` | すべて exit 0（pnpm 137 パッケージ再利用 2.1s、4 パッケージ tsc 完了、CPython 3.12.10 `.venv` 32 パッケージ構築） |
| セットアップ後・厳格診断 | `pnpm run diag:parity -- --strict` | `PASS=10 WARN=0 FAIL=0 INFO=3`, `RESULT: OK`（exit 0） |
| Python 単体テスト（新規） | `uv run --locked --project python pytest python/tests/test_parity_diag.py -v` | 4 passed in 1.93s（exit 0） |
| TypeScript 全テスト | `pnpm test` | 39 files / 439 tests passed in 8.34s（exit 0） |

## 自己監査（死角・誤爆・取りこぼし・限界）
1. **取りこぼし（False Negative）**:
   - `pnpm-lock.yaml` の簡易パーサは `importers` の `specifier` 一致をオフライン検証するが、推移的依存の整合性や `pnpm-lock.yaml` 構文破損までは検証しない。完全検証は `pnpm install --frozen-lockfile --config.strict-dep-builds=false` が担う。
   - `uv lock --check --offline` は `python/.venv` が既に存在する場合、`Using CPython ...` 行を出力しないため `uv.lockfile` 欄の表示が `CPython unknown` になる（実インタプリタのマイナー一致は `workspace.python_venv` 側で `pyvenv.cfg` を読んで検査しているため検出漏れはない）。
   - `packages/*/dist/index.js` の存在のみ確認しており、ソース変更後の古い `dist`（mtime 不整合）は検出しない。
2. **誤爆（False Positive）**:
   - ローカルの `pnpm` パッチ版が `packageManager`（`12.8.1`）と異なるとメジャー一致でも `WARN` になる（`--strict` では exit 1）。意図的な差分検知だが、ローカル更新時は `packageManager` も同期が必要。
3. **実測との乖離・未検証範囲**:
   - GitHub Actions（`ubuntu-latest`）上での実走行は Actions 不使用条件のため未実施。`ci.yml` / `ci-heavy.yml` はファイル解析とローカル同一コマンドでの再現検証にとどまる。
   - Python 全テスト（`tests/` 全体）ではなく新規 `test_parity_diag.py`（4 件）と TS 全テスト（439 件、Python 連携 `usir-forge.test.ts` 含む）を実行した。
