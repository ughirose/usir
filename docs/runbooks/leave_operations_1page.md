# 育休中運用 Runbook（1枚版、2026-12-24）

迷ったら状態を変えずに止める。詳細は末尾の文書。コマンドは PowerShell。
## 1. 毎回の作業（週ソフト180分・ハード300分、active 1件）

初回のみ。最新の main を持つ作業ツリーと台帳を作る。

```powershell
git -C C:\dev\usir fetch origin
git -C C:\dev\usir worktree add --detach C:\dev\usir-leave origin/main
python C:\dev\usir-leave\scripts\leave_mode\leave_mode.py --ledger $env:USERPROFILE\leave_mode\ledger.jsonl init --mode leave
```

毎回。

```powershell
Set-Location C:\dev\usir-leave
$a = 'scripts/leave_mode/leave_mode.py','--ledger',"$env:USERPROFILE\leave_mode\ledger.jsonl",'--json'
python @a status
python @a session start --task-id DEV-XXX --title "件名" --estimated-minutes 30
python @a session stop --note "どこまで"
python @a wip move --task-id DEV-XXX --status done
python @a report --weeks 2
```

- 待ちに回すのは `--status waiting`（2件まで）。予定時間は必ず指定し、週の残り分数以内にする。
- 緊急時のみ `session start` に `--force-reason "理由"` を付ける。

## 2. 1週間以上離れる前と後（`C:\dev\relay` で実行）

```powershell
node tools/restart-verify/check.mjs --save C:\dev\_relay\restart-verify\baseline.json
```

出発前: FAIL を0件にする。未 push を確認。8080 で「今すぐ保存」し、作品を1本ブラウザ外へエクスポート。

```powershell
node tools/restart-verify/check.mjs --baseline C:\dev\_relay\restart-verify\baseline.json
```

帰還後: 終了コード 0=FAIL なし / 1=FAIL あり / 2=実行不可。FAIL がある間は deploy・STOP/HALT 削除・push をしない。`SKIP` の WARN は未確認として扱う。

## 3. 緊急停止と再開

`F:\マイドライブ\Claude-Sync\relay\` に置く。次回の実行（30分間隔）から効く。

- 全体停止: `STOP` を作る。削除で再開。
- リポジトリ単位: `HALT-<repo>.md` を作る。原因を直してから削除する。原因不明なら消さない。
- 稼働確認: `Get-Content C:\dev\relay\log\scheduler.log -Tail 15`

**中止条件**: PC が想定外（`pc.host` FAIL）／Drive が読めない／原因不明の STOP・HALT／バックアップ世代がない（ブラウザのデータを消さない）。

## 4. PC 再構築（目標30分）

Git と GitHub CLI を `winget` で入れ、`gh auth login`、`gh repo clone ughirose/usir C:\dev\usir` の後:

```powershell
Set-Location C:\dev\usir
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\rebuild_pc.ps1 -DryRun
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\rebuild_pc.ps1 -TargetDir C:\dev\usir -RunSmokeTests
powershell -ExecutionPolicy Bypass -File scripts\pc_rebuild\verify_pc_env.ps1 -RepoPath C:\dev\usir -RunSmokeTests
```

認証（GitHub、Drive、Plane、Claude、Antigravity）は本人が再ログインする。未 push の原稿と台帳は世代バックアップから戻す。

## 5. 期限と現状（2026-12-24 時点。参照前に Plane で確認）

| 期限 | 内容 | Plane |
|---|---|---|
| 2026-12-31 | Jules セッション退避 | DEV-3 |
| 2027-01-02 | CI 最小限復旧 | DEV-93 |

- `HALT-usir.md` は 2026-12-24 に解除済み（12-25 確認）。usir は `ci: false` で main の CI は未監視、解除後の実タスク完走は未検証（relay `docs/reports/2026-12-24_usir_halt_v1.md`）。
- 週上限は完全ではない。予定時間を短く申告して延びると300分を超え得る。`status` に `CORRUPTED_LEDGER_LINES` が出たら、台帳の壊れた行を確認する（その行は集計に入らない）。

## 詳細

- 時間上限: [leave_mode.md](leave_mode.md) / 既知の差分: [leave_sim v2](../reports/2026-12-24_leave_sim_v2.md) §4
- PC 再構築: [pc_rebuild_30m.md](pc_rebuild_30m.md)
- relay リポジトリ: `docs/RUNBOOK_restart_after_absence.md`（対処表）、`docs/RUNBOOK_FILE_STORE.md`（配備）
