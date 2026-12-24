# 育休モード（Leave Mode）運用 Runbook

Plane: `DEV-101`（`[常用の床-21]育休モード`） / 関連: `DEV-30`（原器B: Human-Bounded AI DevOps）、`DEV-103`（2週間模擬運用）

## 1. 目的と設計原則
2027年3月の育休開始以降も、人間の稼働を **週3〜5時間以内** に機械的に収め、仕掛かり（WIP）の膨張と文脈スイッチコストによる破綻を防ぐ。

| 制御軸 | 育休モード既定値 | 機械的挙動 |
|---|---:|---|
| 週次ソフト上限 | `180分`（3.0時間） | `decision=warn`（警告出力。`--strict-soft` 時は exit 2 で着手抑制） |
| 週次ハード上限 | `300分`（5.0時間） | `decision=block`（exit 1 で新規セッション開始・新規WIP追加・復帰を自動拒否） |
| 1セッション推奨上限 | `60分` | 予定時間超過時に警告 |
| 放置セッション安全キャップ | `90分` | 育児中断で `stop` 忘れが発生しても記録時間を90分で自動クランプ（`clamped=true`） |
| WIP `active` 上限 | `1件` | 同時仕掛かりを1件に制限。2件目の着手・`waiting` からの復帰を拒否 |
| WIP `waiting` 上限 | `2件` | レビュー待ち・外部待ちの退避枠を最大2件に制限 |
| WIP 総上限（`active + waiting`） | `3件` | `waiting` への無限退避による抜け道を遮断 |

- **設定正本（SSOT）**: `scripts/leave_mode/config.json`
- **台帳**: `.leave_mode/ledger.jsonl`（Append-only JSONL。既定パスは git 管理外、`--ledger` で切替可能）
- **週境界**: ISO週（月曜 00:00 〜 翌月曜 00:00、`Asia/Tokyo`）。週を跨ぐセッションは境界で実経過時間を按分計上する。

## 2. 日常運用コマンド

### 初回セットアップ
```powershell
python scripts/leave_mode/leave_mode.py init --mode leave
python scripts/leave_mode/leave_mode.py status
```

### 作業開始〜終了（標準サイクル）
```powershell
# 1. 着手前ゲート確認（予定30分）
python scripts/leave_mode/leave_mode.py check --action start_session --task-id DEV-102 --estimated-minutes 30

# 2. セッション開始（未登録タスクなら active WIP として同時登録）
python scripts/leave_mode/leave_mode.py session start --task-id DEV-102 --title "1週間放置からの無事故再開" --estimated-minutes 30

# 3. 作業終了（実経過時間を自動記録・90分超は自動クランプ）
python scripts/leave_mode/leave_mode.py session stop --note "設計メモ更新まで"

# 4. 完了または待ちへ遷移して active 枠を空ける
python scripts/leave_mode/leave_mode.py wip move --task-id DEV-102 --status waiting
# または完了時:
python scripts/leave_mode/leave_mode.py wip move --task-id DEV-102 --status done
```

### オフライン作業・レビュー時間の事後記録
```powershell
python scripts/leave_mode/leave_mode.py log --task-id DEV-102 --minutes 20 --note "スマホでPRレビュー" --allow-post-facto
```

### 緊急解除（Break-glass Override）
本番障害・データ保全などやむを得ない場合のみ、`--force-reason` に理由を明記して一時解除できる（空文字は拒否、Append-only 台帳に `override_used=true` と理由を永続記録）。
```powershell
python scripts/leave_mode/leave_mode.py session start --task-id INC-001 --title "緊急復旧" --force-reason "バックアップ破損の即時復旧"
```

## 3. 週次レビューと 2週間模擬運用（`DEV-103` 連携）
毎週日曜夜または月曜朝に以下を実行し、週3〜5時間予算の遵守率・放置クランプ回数・オーバーライド回数を確認する。
```powershell
python scripts/leave_mode/leave_mode.py report --weeks 2 --json
```

### 自動確認（実地の前・エンジン変更後）
```powershell
python scripts/leave_mode/simulate_two_weeks.py
```
一時台帳だけを使う。終了コードは全件 PASS で `0`、GAP か ERROR があれば `1`。2026-12-24 時点は PASS 24 / GAP 11 で、`1` が正常な現状値。GAP の一覧は `docs/reports/2026-12-24_leave_sim_v1.md` §3。

### 実地の2週間（手動）
**開始前**
1. ツールの入った `main` のチェックアウトを1つ決め、2週間はそこから実行する。
2. 台帳は絶対パスで指定する。既定値は実行フォルダからの相対パスのため、場所が変わると別の台帳になる。
```powershell
$ledger = "$env:USERPROFILE\leave_mode\ledger.jsonl"
python -S scripts/leave_mode/leave_mode.py --ledger $ledger init --mode leave
```
**`session start`、`wip add`、`wip move` には `--json` を付ける**（`leave_mode.py --ledger $ledger --json session start …`）。付けないと、台帳に記録した後の画面表示で例外終了する。例外が出たら再実行せず、`status` で記録の有無を確かめる。§2 の例も同じ。

`-S` は起動時間の短縮用（この PC では1回約2.9秒の起動待ちがなくなる）。

**毎回**
1. 開始: `session start --task-id <ID> --estimated-minutes <分>`。予定時間は省略しない（省略すると残り時間を超えても開始できる）。
2. 終了: `session stop`。
3. 忘れた分は `log --task-id <ID> --minutes <分> --at <終了時刻> --allow-post-facto --note "記録漏れ"` で足す。

**毎週日曜の夜**: `report --weeks 2 --json` を保存し、記録漏れの回数、中断の回数、負担の自己評価（1〜5）を DEV-103 にコメントする。緊急解除の回数は台帳の `override_reason` を見て手で数える（集計値は正しくない）。

**合格基準**
| 項目 | 基準 |
|---|---|
| 週の合計 | 2週とも300分以下（`total_minutes` の値で判定する） |
| 緊急解除 | 2週で1回以下、理由の記載あり |
| 記録漏れ | 全セッションの20%以下 |
| 台帳 | `corrupted_ledger_lines` が0 |
| 負担 | 自己評価が2週とも3以下（1=軽い、5=続けられない） |

**中止条件**: 週300分を超えた、台帳が読めない（コマンドがエラーで終わる）、負担が5になった、のいずれか。中止した時点の台帳を残し、理由を DEV-103 に書く。

## 4. ローカルフック / Relay 連携時の終了コード規約
`leave_mode.py check` は機械連携用に以下の終了コードを返す:
- `0`: 許可（`allow`、または `--strict-soft` 未指定時の `warn`、または `--force-reason` 付き `override`）
- `1`: 拒否（`block`: ハード上限5h超過、WIP上限超過、または別セッション稼働中）
- `2`: 厳格ソフト上限拒否（`--strict-soft` 指定時の `warn`）または不正引数
