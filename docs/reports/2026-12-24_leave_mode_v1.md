# 育休モード（週3〜5時間上限・WIP制限）実装レポート v1 (2026-12-24)

Plane: `DEV-101`（`[常用の床-21]育休モード`） / ブランチ: `feat/leave-mode-v1` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル検証のみ）

## 結論
1. **週3〜5時間の人間時間上限と仕掛かり（WIP）制限を機械的に強制する育休モード基盤一式を実装した**:
   - **設定正本（`scripts/leave_mode/config.json`）**: 育休モード（`leave`）と通常モード（`normal`）の2プロファイルを単一正本（SSOT）として宣言。育休モード既定値は **週次ソフト上限 180分（3.0時間）**、**週次ハード上限 300分（5.0時間）**、1セッション推奨上限 60分、放置セッション安全キャップ 90分、WIP制限 **`active` 最大1件 / `waiting` 最大2件 / 総WIP（`active+waiting`）最大3件**。さらに `leave_mode_bounds` により育休モードのハード上限を 180〜300分（3〜5時間）の範囲に機械拘束する。
   - **判定エンジン・CLI（`scripts/leave_mode/leave_mode.py`）**: Python 3.11+ 標準ライブラリのみ（外部依存ゼロ）で動作し、Append-only JSONL 台帳（既定 `.leave_mode/ledger.jsonl`）をリプレイして週次消費時間・稼働中セッション経過時間・WIP件数を算出し、ゲート判定（`allow` / `warn` / `block` / `override`）と終了コード（`0` / `1` / `2`）を返す。ISO週境界（月曜 00:00 JST）を跨ぐセッションの実経過時間按分、育児中断による放置セッションの90分自動クランプ、稼働中セッションがあるタスクの誤遷移防止、および緊急解除（`--force-reason` 必須＋監査証跡記録）を実装。
   - **運用 Runbook（`docs/runbooks/leave_mode.md`）**: 日常の開始〜終了サイクル、オフライン作業の事後計上、緊急解除手順、週次レビュー・2週間模擬運用（`DEV-103`）手順、およびローカルフック／Relay連携用の終了コード規約を整理。
   - **自動検証テスト（`python/tests/test_leave_mode.py`）**: 設定正本不変条件、ソフト/ハード上限境界値（179m/180m/280m+30m予定/300m/翌週リセット）、WIP制限と稼働中セッション保護、週跨ぎ按分と放置90分クランプ、緊急解除監査と破損JSONL耐性、および `DEV-103` 相当の2週間細切れ模擬運用ストレステストの計6テストを追加し全件通過を確認した。

## 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 採用理由 |
|---|---|---|
| Plane チケットの扱い | 既存の `DEV-101`（`[常用の床-21]育休モード`）を更新・進行・完了記録に使用 | `DEV` プロジェクトのロードマップ（`DEV-30` 配下）に同一スコープの未着手チケット（`Inbox`）が既に存在したため、`DEV-97` の前例と同様に重複起票を避け正規チケットを消化する方が台帳の一貫性が高い。 |
| 週3〜5時間上限の二段階化 | ソフト上限 `180分`（3.0h: `warn`）／ハード上限 `300分`（5.0h: `block`） | 3時間到達時点で新規着手に注意喚起しつつ、5時間到達または予定時間込みで5時間超過時に機械的ブロック（exit 1）することで、柔軟性と絶対上限を両立できる。`--strict-soft` で3時間厳格停止も切替可能。 |
| WIP 制限の構成 | `active <= 1`、`waiting <= 2`、`total_open (active+waiting) <= 3` | 育休中の細切れ稼働（15〜45分）では同時仕掛かりが最大の文脈スイッチ源になるため `active=1` とし、かつ `active` を `waiting` へ無限退避させる抜け道を `waiting=2`・`total=3` で塞いだ。 |
| 状態永続化方式 | Append-only JSONL 台帳（`.leave_mode/ledger.jsonl`、`.gitignore` 登録） | 既存の `state_ledger.py`（`DEV-89`）等と設計思想を統一し、改ざん・巻き戻しを防ぎつつ、`DEV-103`（2週間模擬運用）の事後集計や監査ログ（オーバーライド回数・放置クランプ回数）をそのまま再現できる。 |
| 週跨ぎセッションの計上 | ISO週境界（月曜 00:00 `Asia/Tokyo`）で実経過時間を按分計上 | 日曜深夜〜月曜未明の作業で旧週の超過をすり抜けたり新週予算を不当に消費する境界バグを防ぎ、数学的に正確な週次集計を保証する。 |
| 放置セッション対策 | `stale_session_timeout_minutes = 90` 分で自動クランプ＋`clamped=true` 記録 | 育児中の突発中断で `session stop` を忘れた際、8時間放置がそのまま週5時間予算を丸ごと消費して週の残りが全面ロックされる運用事故を防ぐ。 |
| 実装言語・依存 | Python 3.11+ 標準ライブラリのみ（Windows `tzdata` 不在時フォールバック付） | 追加パッケージ導入なしで既存 `.venv`／システム Python から即座に動作し、Windows PowerShell 環境での文字化け（CP932）や `ZoneInfoNotFoundError` も回避できる。 |

## ローカル検証・実測結果（別 worktree・GitHub Actions 不使用）

| 検証項目 | 実行コマンド / 内容 | 実測結果 |
|---|---|---|
| 単体・境界・ストレステスト | `python -m pytest -v --tb=short python/tests/test_leave_mode.py` | **6 passed in 9.35s**（exit 0） |
| 設定正本・異常系検証 | `test_config_ssot_invariants`（育休ハード上限 360m / 120m の拒否確認） | PASS |
| 予算境界・翌週リセット | `test_weekly_budget_soft_warn_and_hard_block_boundaries`（179m→ALLOW / 180m→WARN / 280m+30m→BLOCK / 300m→BLOCK / 翌月曜→0m ALLOW） | PASS |
| WIP制限・稼働セッション保護 | `test_wip_limits_and_active_session_guard`（active=1, waiting=2, total=3 のブロックとセッション稼働中タスク移動拒否） | PASS |
| 週跨ぎ按分・放置クランプ | `test_cross_week_proration_and_stale_session_clamp`（日曜23:40〜月曜00:10を20m/10m按分、8時間放置→90mクランプ） | PASS |
| 緊急解除監査・破損JSONL耐性 | `test_override_audit_and_corrupted_ledger_resilience`（空理由exit 2、理由付override記録、破損行1件スキップ継続） | PASS |
| 2週間模擬運用ストレス | `test_two_week_simulated_leave_stress_scenario`（W09: 225m/6セッション、W10: 240m/放置クランプ1件、超過予定75m拒否） | PASS |
| 人間向けCLIスモーク | `leave_mode.py init --mode leave` → `status` | exit 0（`[LEAVE] decision=ALLOW week=2027-W09 time=0.0m/180m(soft)/300m(hard) wip=active:0/1,waiting:0/2,total:0/3`） |

## 変更ファイル
- `scripts/leave_mode/__init__.py`（新規: パッケージ初期化）
- `scripts/leave_mode/config.json`（新規: 育休／通常モードの予算・WIP上限 SSOT マニフェスト）
- `scripts/leave_mode/leave_mode.py`（新規: Append-only 台帳リプレイ、週次予算・WIPゲート判定エンジン＆CLI）
- `docs/runbooks/leave_mode.md`（新規: 育休モード日常運用・緊急解除・`DEV-103` 連携 Runbook）
- `python/tests/test_leave_mode.py`（新規: 単体・境界・異常系・2週間模擬運用ストレステスト 6件）
- `.gitignore`（更新: 実行時台帳ディレクトリ `.leave_mode/` を追跡対象外に追加）
- `docs/reports/2026-12-24_leave_mode_v1.md`（本レポート）

## 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - 実際に90分を超えて連続作業したケース（例: 休日に120分まとまって作業）でも、`stale_session_timeout_minutes=90` により90分でクランプされる。意図的に90分超の連続作業を記録したい場合は、60分ごとにセッションを区切るか差分を `log` コマンドで明示計上する必要がある。
   - `add_wip --status waiting` も週ハード上限（5h）到達後はブロックされる。単なるメモ的なバックログ投入まで止められるため、未着手タスクの起票は Plane の `Inbox` に逃がし、本ツールには「仕掛かり候補（`active` / `waiting`）」のみを載せる運用境界を守る必要がある。
2. **取りこぼし（False Negative）**:
   - 本ツールは自己申告／CLI経由（`session start/stop`, `log`）の記録に依存しており、CLIを通さずに行ったブラウザ確認・思考時間・スマホでの Plane 閲覧は自動捕捉されない。
   - Plane や GitHub PR との自動双方向同期（例: Plane で `In Progress` に動かした瞬間に自動で `wip add` する Webhook／デーモン）は v1 スコープ外としている（GitHub Actions 不使用・ローカル完結優先のため）。
   - `corrupted_ledger_lines` は破損行を安全にスキップしてカウント開示するが、破損行に本来含まれていた作業時間は復旧されない（運用上 `corrupted_ledger_lines > 0` を検知したら手動確認する）。
3. **物理的事実との乖離**:
   - 今回の2週間模擬運用テストは決定論的なタイムスタンプ注入による自動検証であり、実際の育児下での突発中断頻度・スマホ単体での操作性・1週間放置後の復帰摩擦は、次段の `DEV-102`（1週間放置からの無事故再開）および `DEV-103`（育休モード2週間模擬運用）で実地検証する必要がある。
