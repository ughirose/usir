# 負の知識台帳 v1 (2026-12-24)

Plane: `DEV-78` / ブランチ: `feat/negative-ledger-v1` / GitHub Actions: 不使用（`[skip ci]`、ローカル検証のみ）

## 結論
1. **Append-only 負の知識台帳（`scripts/viewer/negative_ledger.py`）を新設**:
   - 棄却理由（`kind: "rejection"`）と過編集の失敗事例（`kind: "over_edit"`）を、既存行を書き換えない厳格な Append-only JSONL（`negative_ledger.jsonl`, `schema: "usir.negative_ledger/1"`）として蓄積する。
   - 各レコードに単調増加 `seq`・`prev_sha256`・`entry_sha256` のハッシュ連鎖を付与し、`verify_ledger()` で改ざん・欠落・JSON 破損を検出する。既存行の破壊を禁止したまま除外を撤回できるよう、`kind: "supersede"`（`supersedes_id` 参照）で履歴を保った無効化を行う。
   - `scope: "work"` と `scope: "global"` を分離し、作品固有の固有名詞・棄却条件が他作品へ漏洩しない（Zero Target-Leakage）設計とした。
2. **次回生成・判定の除外条件へ直接接続**:
   - **除外ルールコンパイラ（`compile_exclusions` / `ExclusionRules`）**: 有効レコードを人物除外語・移動除外条件・診断指摘除外条件・過編集ガード（`forbidden_replacements` / `before_pattern` / `after_pattern` / `max_edit_ratio`）へコンパイルし、LLM 生成・判定用の `[負の知識台帳・除外条件（厳守）]` プロンプトブロック（`to_prompt_constraints()`）も決定論的に出力する。
   - **次回候補生成（`scripts/viewer/annotation_suggest.py`）**: `suggest(..., negative_exclusions=...)` で既棄却の人物語を `known` へ統合し、移動候補を `filter_moves()` で除外する（未指定時は既存出力と完全互換）。
   - **次回判定・指摘生成（`scripts/viewer/build_items.py` / `scripts/viewer/build_viewer.py` / `python/usir_py/pairwise_judge.py`）**: `build_items.build(..., negative_exclusions=...)` で誤検知診断を除外し、`build_viewer.build` は `characters.yaml` 隣接の `negative_ledger.jsonl` を自動検出して適用（除外件数を `STATS[work]["negative_excluded_diagnostics"]` へ記録）。`pairwise_judge.build_pairwise_prompt(..., negative_constraints=...)` へ除外条件ブロックを注入可能にした。
   - **編集 UI / API・CLI 連携（`scripts/viewer/viewer_cli.py`）**: `POST /api/negative` を新設し、さらに `POST /api/ops` で `status: "rejected"` かつ `rejectionReason` 指定時に `negative_ledger.jsonl` へ自動追記する。`negative_ledger.py` 単体 CLI（`append` / `verify` / `compile` / `check-edit`）と `viewer_cli.py --negative-ledger` も追加した。

## 変更ファイル
- `scripts/viewer/negative_ledger.py`（新規: Append-only JSONL 台帳・ハッシュ連鎖検証・除外ルールコンパイラ・過編集ガード・CLI）
- `scripts/viewer/annotation_suggest.py`（`suggest()` に `negative_exclusions` 連携を追加）
- `scripts/viewer/build_items.py`（`build()` に `negative_exclusions` / `excluded_items` 連携を追加）
- `scripts/viewer/build_viewer.py`（隣接 `negative_ledger.jsonl` 自動読込と候補生成・指摘フィルタ連携、`STATS` 記録）
- `scripts/viewer/viewer_cli.py`（`--negative-ledger`、`POST /api/negative`、`/api/ops` 棄却理由の自動追記）
- `python/usir_py/pairwise_judge.py`（`build_pairwise_prompt()` に `negative_constraints` 任意引数を追加）
- `python/tests/test_negative_ledger.py`（新規: 8 テスト、実文学データ『二百十日』`000148_000751` 連携・HTTP API・CLI 含む）
- `docs/reports/2026-12-24_negative_ledger_v1.md`（本レポート）

## 実測検証（別 worktree・Actions 不使用）

| 検証対象 | コマンド | 結果 |
|---|---|---|
| 新規＋中核回帰テスト | `uv run --locked pytest tests/test_negative_ledger.py tests/test_viewer_edit.py tests/test_phase28_pairwise.py tests/test_viewer_annotation.py -q` | 68 passed in 10.37s（exit 0） |
| ビューア全回帰スイート | `uv run --locked pytest tests/test_viewer_*.py tests/test_ledger_structure.py tests/test_negative_ledger.py -q` | 546 passed, 1 skipped in 29.65s（exit 0） |
| 100件追記・検証・コンパイル負荷試験 | 100件連続 `append_entry` + `verify_ledger` + `load_exclusions` | `100_append=0.767s`（7.7ms/件）, `verify=6.9ms`, `compile=0.9ms`, `ok=True`, `active=100` |
| 実データ統合（『二百十日』`000148_000751`） | `test_annotation_suggest_and_build_items_exclude_recorded_rejections` | 人物候補・移動候補・S1診断指摘の3種すべてが次回生成・判定から除外され、`STATS["negative_excluded_diagnostics"]==1` を確認 |

## 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - `over_edit` の `before_pattern` / `after_pattern` に広すぎる正規表現（例: `入` や `。`）を登録すると、正当な最小編集でも `pattern_replacement` や `protected_pattern_lost` が誤発火する。対策として `forbidden_replacements` は「編集前に存在せず編集後に新規出現した語のみ」を検出する仕様としたが、正規表現の粒度設計は登録側に委ねられる。
   - `diagnostic` 除外で `scene` や `ref` を省略し `rule` のみ指定すると、当該作品の同ルール指摘を全件除外してしまう。運用上は `scene` / `ref` / `span_text` のいずれかを併記する運用が望ましい。
2. **取りこぼし（False Negative）**:
   - `check_edit()` の `edit_ratio` は `difflib.SequenceMatcher` による文字単位の編集率であり、1〜2文字の改変でも意味を反転させる過編集（例: 「行った」→「行かぬ」）は `max_edit_ratio` だけでは検知できない（`before_pattern` / `after_pattern` との併用が必要）。
   - `excluded_person_terms` は完全一致（正規化後の文字列一致）のみを対象とするため、表記ゆれ・未登録の別名は自動では除外されない（`match.aliases` への明示登録が必要）。
   - `viewer_editor.py` のブラウザ画面上に専用の「棄却理由入力欄」UI は今回追加していない（バックエンド `POST /api/negative`・`/api/ops` の `rejectionReason`・CLI・Python API を整備済み）。
3. **性能・運用上の制約**:
   - `append_entry()` は改ざん済み台帳への追記を防ぐため毎回 `verify_ledger()`（全行走査）と `os.fsync()` を実行する（100件時点で 7.7ms/件、$O(N)$）。1ファイルあたり数千〜数万件規模に肥大化した場合は末尾ハッシュキャッシュまたはローテーションが必要になる。
   - 並行書き込みに対するファイルロック（`fcntl`/`msvcrt`）は未実装。`ViewerServer` は意図的にシングルスレッド（`HTTPServer`）のため通常運用では競合しないが、外部 CLI と同時追記すると `seq` 競合が起こりうる。
   - GitHub Actions は不使用条件（`[skip ci]`）のため、CI ランナー上での実走行は未実施。
