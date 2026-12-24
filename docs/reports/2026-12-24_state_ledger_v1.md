# 状態遷移台帳＋執筆ログ v1 (2026-12-24)

Plane: `DEV-89` / ブランチ: `feat/state-ledger-v1` / GitHub Actions: 不使用（`[skip ci]`、ローカル検証のみ）

## 結論
1. **Append-only 状態遷移台帳＋執筆ログ（`scripts/viewer/state_ledger.py`）を新設**:
   - 確定・棄却・改稿・削除・伏線状態遷移・場面注釈（`kind: "transition"`）と、本文の改稿・執筆メモ（`kind: "writing_log"`）を、既存行を書き換えない厳格な Append-only JSONL（`state_ledger.jsonl`, `schema: "usir.state_ledger/1"`）として記録する。
   - 各レコードに単調増加 `seq`・`id`（`stl-000001` 形式）・`prev_sha256`・`entry_sha256` のハッシュ連鎖を付与し、`verify_ledger()` で改ざん・欠落・JSON 破損・未登録の内部因果参照を検出する。既存行を破壊せず訂正・撤回できるよう、`kind: "supersede"`（`supersedes_id` 参照）を設けた。
   - 因果構造は `cause: {caused_by, reason, trigger, negative_entry_ids}` として保持し、`trace_causality()` で任意エントリから祖先・子孫の因果 DAG と外部参照（`neg-*` / `diag:*` 等）を決定論的に追跡できる。
   - 執筆ログの `writing` ペイロードは本文丸ごとを複製せず、`scenes`・`before_sha256` / `after_sha256`・`before_chars` / `after_chars` / `char_delta`・400字上限の `diff_summary` のみを保存する（出力バイト数・台帳肥大化の抑制）。
2. **ビューア編集サーバ・負の知識台帳・CLI への統合**:
   - **自動状態遷移記録（`scripts/viewer/viewer_cli.py`）**: `POST /api/ops` の適用前後（`before_doc` / `after_doc`）を差分比較し、`state_ledger.record_ops_transitions()` で確定・棄却・改稿・伏線回収・自動採番 ID 作成を自動追記する（変化のない no-op 更新では空レコードを出力しない）。棄却時に `negative_ledger.jsonl` へ追記された場合は、その `neg-*` ID を `cause.negative_entry_ids` へ自動接続する。
   - **専用 API / CLI**: `GET /api/state-log`（サマリ・タイムライン・`?trace=<id>` 因果追跡、件数上限 200）・`POST /api/state-log`（執筆ログ・遷移・supersede の直接追記）・`viewer_cli.py --state-ledger`・`state_ledger.py` 単体 CLI（`append` / `verify` / `trace` / `summary`）を追加した。
   - **ビューア統計連携（`scripts/viewer/build_viewer.py`）**: `characters.yaml` 隣接の `state_ledger.jsonl` を自動検出し、件数・因果リンク数・負の知識台帳リンク数を `STATS[work]["state_ledger"]` へ記録する。

## 変更ファイル
- `scripts/viewer/state_ledger.py`（新規: Append-only JSONL 台帳・ハッシュ連鎖検証・因果 DAG 追跡・タイムライン復元・`viewer_ops` 差分抽出・CLI）
- `scripts/viewer/viewer_cli.py`（`--state-ledger`、`GET/POST /api/state-log`、`/api/ops` の自動遷移記録と `negative_ledger` 因果連携）
- `scripts/viewer/build_viewer.py`（隣接 `state_ledger.jsonl` 自動読込と `STATS[work]["state_ledger"]` 記録）
- `python/tests/test_state_ledger.py`（新規: 5 テスト、改ざん検知・因果 DAG・バリデーション・実文学データ『二百十日』`000148_000751` の HTTP API 結合・CLI・100件負荷試験）
- `docs/reports/2026-12-24_state_ledger_v1.md`（本レポート）

## 実測検証（別 worktree・Actions 不使用）

| 検証対象 | コマンド | 結果 |
|---|---|---|
| 新規＋中核回帰テスト | `uv run --locked pytest tests/test_state_ledger.py tests/test_negative_ledger.py tests/test_viewer_edit.py tests/test_viewer_annotation.py -q --tb=short` | 64 passed in 10.31s（exit 0） |
| ビューア＋台帳全回帰スイート | `tests/test_viewer_*.py` + `test_ledger_structure.py` + `test_negative_ledger.py` + `test_state_ledger.py` | 551 passed, 1 skipped in 30.54s（exit 0） |
| 100件連続追記・検証・99ホップ因果追跡 | 100件連続 `append_entry` + `verify_ledger` + `trace_causality(..., max_depth=100)` | `100_append=0.703s`（7.0ms/件）, `verify=6.31ms`, `trace99=1.05ms`, `ok=True`, `active=100`, `ancestors=99`, `52,364 bytes` |
| 実データ結合（『二百十日』`000148_000751`） | `test_viewer_server_ops_and_state_log_integration_on_real_work` | 確定・棄却（`neg-*` 連携）・伏線回収・自動 ID 新規作成・no-op 非発火・`writing_log` 因果追跡・`STATS["state_ledger"]` 反映を確認 |

## 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - `record_ops_transitions()` は `POST /api/ops` の 1 リクエスト内で同一エンティティに複数 op が含まれても `seen_targets` で 1 件に畳み込むが、別リクエストでフィールドの軽微な表記修正（空白トリム等）を保存した場合も `action: "revise"` として記録される。実質的な設定変更か体裁調整かの区別は `changes` 差分と `reason` の記述に委ねられる。
2. **取りこぼし（False Negative）**:
   - `characters.yaml` をテキストエディタで直接編集した場合や、外部スクリプトで `ledger_edit.save_ledger_doc()` のみを直接呼んだ場合は `state_ledger.jsonl` へ自動記録されない（`viewer_cli.py` の `/api/ops`・`/api/state-log`・`state_ledger.py` CLI 経由が前提）。
   - `POST /api/ops` で `state_ledger.jsonl` 自体が外部から改ざん済みだった場合、`apply_and_save()` は設定台帳（`characters.yaml`）の保存自体を巻き戻さず `stateEntries` を省略して成功を返す（編集内容の消失を防ぐ設計だが、改ざん状態への気づきが遅れるリスクがある。定期的な `state_ledger.py verify` の実行を推奨）。
   - ブラウザ画面（`viewer_editor.py`）上に専用の「執筆ログ入力・因果タイムライン閲覧」UI パネルは今回追加していない（バックエンド `GET/POST /api/state-log`・`/api/ops` 自動記録・CLI・Python API を整備済み）。
3. **性能・運用上の制約**:
   - `negative_ledger.py` と同様に、`append_entry()` は改ざん済みファイルへの追記を防ぐため毎回 `verify_ledger()`（全行走査 $O(N)$）と `os.fsync()` を実行する（100件時点で 7.0ms/件）。数千件規模に増えた場合は末尾ハッシュキャッシュまたは世代ローテーションが必要になる。
   - 並行書き込みに対する OS ファイルロックは未実装。`ViewerServer` はシングルスレッドだが、外部 CLI から同時に追記すると `seq` 競合が起こりうる。
   - GitHub Actions は不使用条件（`[skip ci]`）のため、CI ランナー上での実走行は未実施。
