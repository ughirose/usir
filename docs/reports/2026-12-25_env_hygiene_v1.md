# 健全性監査 v7 P2 環境衛生レポート（2026-12-25）

対象: 健全性監査 v7（usir PR #63, Plane: DEV-106）§5 残作業の P2 環境衛生項目。
作業ブランチ: `chore/env-hygiene-v1`（起点 `origin/main` `8017560`、作業用 worktree `C:\dev\_wt\usir-hygiene`）。GitHub Actions 不使用（`[skip ci]`、検証はローカルのみ）。

---

## 1. 事前固定した合格ラインと実施結果

| # | 項目 | 事前合格ライン | 実施結果 | 判定 |
|---|---|---|---|---|
| 1 | `usir` `README.md` 修正（v7 §4-3） | 新 worktree で TS テストを通すための `pnpm install` / `pnpm run build` / `cd python && uv sync --locked` 手順を明記 | `README.md`「基本コマンド」に初回セットアップ手順を追記 | **達成** |
| 2 | `usir` `scripts/harness.py` 修正（v7 §4-4） | `node_modules` 未配置時に Vitest を省略して成功（0）を返さず、終了コード非 0 で失敗すること | `run_typescript_tests()` の `return True` をエラー出力＋`return False`（終了コード 1）へ変更。`node_modules` 無しの worktree で `python scripts/harness.py test:ts` が `EXIT_CODE=1` を返すことを実測確認 | **達成** |
| 3 | `usir` 全テスト検証 | 修正後 worktree 上で `python scripts/harness.py test` が終了コード 0・失敗 0 で通過すること | `C:\dev\_wt\usir-hygiene` で `pnpm run build`＋`uv --directory python sync --locked` 後に実行し、Python `1640 passed, 30 skipped, 0 failed`（173.26s）、TS `39 files, 441 passed, 0 failed`（3.36s）、終了コード `0` | **達成** |
| 4 | `C:\dev\usir\python\.venv` 同期（v7 §4-5） | `pyyaml` と `jsonschema` が同期され `import yaml, jsonschema` が通ること（`C:\dev\usir` のブランチ・追跡ファイルは変更しない） | `uv pip install --python C:\dev\usir\python\.venv\Scripts\python.exe jsonschema==4.26.0 pyyaml==6.0.4` を実行し、`yaml: 6.0.4`・`jsonschema: 4.26.0` の import 成功を確認 | **達成** |
| 5 | `C:\dev\worldcraft-headless-audit-v2` の扱い（v7 §4-6） | 未保存変更・stash・未送信コミット・再生成不可ファイルが無い根拠を確認できた場合のみ削除すること | 実ファイル `0件`・ディレクトリ `851個`（ジャンクション `551個` はすべて内部向き、実体ディレクトリ `300個`）・`.git` なしを確認し、`cmd /c rmdir /s /q` で安全に削除（`Test-Path` = `False`） | **達成** |
| 6 | `DEV-20` の確認・照合（v7 §4-1） | `OPEN_DECISIONS.md` と未決 5 点を照合し、機械的に進められる範囲を Plane に反映すること | 5 点中 2 点は決着済み（段 B 確定）、3 点は `OPEN_DECISIONS.md` に `[ ]` で残存（§3）。Plane `DEV-20` に照合結果コメントを追記 | **達成** |

---

## 2. 検証で観測した死角・限界

1. **Windows MAX_PATH（260文字制限）によるテスト失敗**:
   - 初回の長いパス（`brain/<uuid>/scratch/wt-usir-env-hygiene`、約104文字）では、`scripts/sensor_runner/cache/l2/<64>/<64>.json`（相対159文字）の合計が 263文字に達し、`tests/test_sensor_runner_step9.py::test_default_model_id_is_the_seed_annotator_and_not_unspecified` のみが `FileNotFoundError` で失敗した（他 Python 1,639件・TS 441件は通過）。
   - 短いパス `C:\dev\_wt\usir-hygiene` へ移した再実行では 1,640件すべて通過した。
2. **`pnpm install` の `ERR_PNPM_IGNORED_BUILDS`**:
   - 新規 worktree で `pnpm install` を実行すると `esbuild@0.21.5` のビルドスクリプト未承認により終了コード `1` が返る（`health_audit_v6.md` §6 と同一）。パッケージの配置自体は完了しており、後続の `pnpm run build` および `pnpm test` は正常終了した。
3. **`C:\dev\usir\python\.venv` のブランチ差分**:
   - `C:\dev\usir` は `phase2/gold-audit` ブランチのまま別状態にあり、`pyproject.toml` / `uv.lock` に `pyyaml` / `jsonschema` が未記載のため、同ディレクトリで `uv sync --locked` を行っても入らない。今回は追跡ファイルに触れず `uv pip install` で `origin/main` のロック版（`6.0.4` / `4.26.0`）を同期したため、同ブランチ上で `uv run --locked` を実行すると再度外れる可能性がある。

---

## 3. DEV-20 と OPEN_DECISIONS.md の照合結果

Plane `DEV-20`（「段B判定（12/20）前の未決事項を決める」、状態: `Inbox`）が挙げる未決 5 点を Google Drive `Claude-Sync/OPEN_DECISIONS.md` と照合した。

- **決着済み（2点）**:
  1. `12-15のCI赤4件の扱い` → `OPEN_DECISIONS.md` L38 で `[x]`（12/20 段 B は「基準を満たす」で確定済み、`DEV-29`）。
  2. `停止中のusir 6件（pnpm test の扱い）` → `OPEN_DECISIONS.md` L39 で `[x]`（ビルド済み checkout で exit 0 / 436 passed で緑と判定）、L29-31（`usir-simd.test.ts` も usir PR #23 で修正済み）。
- **未決のまま残存（3点、判断者: Yuji）**:
  3. `v3のRを使うか` → `OPEN_DECISIONS.md` L40 `[ ]`（Decision 2 実験 v3: R の閾値を候補絞り込みに使うか、見送るか）。
  4. `しきい値15%` → `OPEN_DECISIONS.md` L41 `[ ]`（relay: Partner antigravity の残量しきい値 15% を変えるか）。
  5. `キーと影記録` → `OPEN_DECISIONS.md` L36-37 `[ ]`（`GEMINI_API_KEY` 削除と AI Studio キー無効化・影記録停止要否）、L42 `[ ]`（Decision 2 影記録の判定時期・必要件数、DEC-155）。

Plane `DEV-20` には上記照合結果をコメントとして記録した（未決 3 点は人間判断待ちのためクローズせず維持）。

---

## 4. 範囲外（未実施）

- **8080 反映・実機確認**: 本タスクのスコープ外のため未実施（8080 は `worldcraft-workspace` の Plotailor 配信元であり、`usir` の `README.md` / `scripts/harness.py` 変更は 8080 に影響しない）。
- **GitHub Actions・他リポジトリのテスト**: `[skip ci]` 運用のため Actions 不使用。`worldcraft` / `nishiki` / `relay` のテストおよび E2E は未実施。
