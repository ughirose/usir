# pytest 残り12件の解消（2026-12-08）

## 決定・変更
- viewer の3 CLI（`dryrun_adopt` / `dryrun_impact` / `ledger_structure`）は直接実行時に stdout/stderr を UTF-8 にする。パイプ・リダイレクト出力は cp932 から UTF-8 に変わる。
- `run_step1_f9.py` の help の `%` を `%%` にした。
- forge の Python/TS 一致テストは、`pnpm install` 済みなら毎回 `usir-core` をビルドし、未導入なら skip（古い `dist/` で通るのを避ける）。
- v5 gate3a の2件は、青空文庫キャッシュ106件が揃わなければ skip（テスト内でダウンロードしない）。
- 判定ロジック・較正値・閾値は変更していない。

## 実測（Windows、CPython 3.14、基点 `595fa8d`）
| 条件 | 結果 |
|---|---|
| 変更前 `uv run pytest` | 12 failed / 908 passed / 27 skipped |
| 変更後、依存・キャッシュなし | 920 passed / 31 skipped |
| 変更後、依存・キャッシュあり（`PYTHONUTF8=1`） | 924 passed / 27 skipped |
| `python scripts/harness.py test`（依存・キャッシュあり） | 終了コード0。pytest 924 passed / 27 skipped、Vitest 378 passed |

## 注意・未完了
- `pnpm install --frozen-lockfile` は `ERR_PNPM_IGNORED_BUILDS`（esbuild）で非0終了する。build script は承認していない。上記の実行には支障がなかった。
- Vitest の CLI テストは各パッケージの `dist` が必要。未ビルドでは 5件失敗。ビルド直後の1回で2件失敗（失敗名は未記録、原因未特定）、その後の3回は全通過。
- 27件の skip（torch、nishiki バイナリ等）は未検証。Linux では未実行。
