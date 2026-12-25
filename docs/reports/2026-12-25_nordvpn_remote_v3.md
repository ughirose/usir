# NordVPN起因切断対策 最終確認レポート v3 (2026-12-25)

Plane: `DEV-144`（`DEV-112` / `DEV-126` フォローアップ） / ブランチ: `feat/nordvpn-remote-v3` / GitHub Actions: 不使用（`[skip ci]`、別 worktree 検証後に削除） / 秘匿情報: トークン・個人IPは全件マスク済み

## 1. 結論

1. **監査ツール・回帰テスト・バイト数上限の健全性を最終確認した**:
   - `origin/main`（`889dff5`）基点の別 worktree にて `pytest python/tests/test_nordvpn_remote.py -v` を実行し、**17 passed / 0 failed**（4.15s）を確認した。
   - `scripts/nordvpn/verify_nordvpn_remote.py` の実機実行で Text（4,096B / 256B）および JSON（2,048B / 8,192B）の全パターンが指定バイト上限以内・有効 UTF-8・トークン非混入であることを確認した。
2. **現行 PC の NordVPN 設定は v2 時点から未変更（手動 GUI 切替待ち）**:
   - 2026-12-25 11:05 JST 時点の実機監査は `STATUS: FAIL`（`SplitTunneling:IsEnabled=True`, `Mode=VpnDisabledForApps`, 登録 4 アプリのまま、検出した Chrome/Claude 系 6 バイナリすべて未除外）。
   - `C:\ProgramData\NordVPN\settings.db-wal` の最終更新は `2026-12-24 19:27:56` のままであり、2026-12-25 の NordVPN ログ 6 件もすべて 0 bytes（新規 VPN 接続イベントなし）。
   - 非管理者権限（`IsAdmin=False`、`settings.db` は `BUILTIN\Users:(RX)` のみ）の境界を遵守し、設定の直接書き換えは行っていない。`DEV-144`（最終確認 v3）は完了とし、`DEV-112` は手動 GUI 切替と VPN 接続下 5〜10 分の連続稼働確認が完了するまでオープン維持とする。

## 2. 最終確認 実測データ（全数計上、2026-12-25 11:05 JST）

| 検証項目 | 実測結果 | 備考 |
|---|---|---|
| `pytest python/tests/test_nordvpn_remote.py -v` | **17 passed / 0 failed**（4.15s、rc=0） | UTF-8 境界（0〜128B）、シークレットマスク、案A/案B 判定、CLI バイト上限 |
| 実機監査 Text（`--max-bytes 4096`） | `STATUS: FAIL`（rc=1、**1,490 bytes** <= 4,096B） | 有効 UTF-8、6/6 バイナリ未除外、`claude-code` 2世代（`2.1.355` / `2.1.358`） |
| 実機監査 JSON（`--max-bytes 2048`） | `STATUS: FAIL`（rc=1、**86 bytes** <= 2,048B） | 超過時に有効な要約 JSON へ自動縮退 |
| 実機監査 JSON（`--max-bytes 8192`） | `STATUS: FAIL`（rc=1、**4,873 bytes** <= 8,192B） | 全量 JSON 出力（有効 UTF-8） |
| 実機監査 Text（`--max-bytes 256`） | `STATUS: FAIL`（rc=1、**256 bytes** <= 256B） | 厳格境界・有効 UTF-8 |
| `settings.db*` 最終更新 | `db`: 2026-10-20 / `-shm`: 2026-12-14 / `-wal`: **2026-12-24 19:27:56** | v2（07:56 JST）から不変、`IsAdmin=False` |
| NordVPN サービス / 当日ログ | `nordvpn-service` 等 3 件 `Running`、`norddns` は `Stopped` | 2026-12-25 ログ 6 件はいずれも 0 bytes（00:00〜00:10 JST 生成） |
| `NordLynx`（Meshnet）状態 | `Connected`、Metric=5、MTU=1380(IPv4)/1420(IPv6) | IPv6 DNS `fec0:0:0:ffff::1..3` 残存 |
| 到達性（非 VPN 経路） | `claude.ai` IPv4:`403` / IPv6:`000`、`api.anthropic.com` IPv4:`404` | v1/v2 と同一傾向 |

## 3. 推奨案による自律判断

| 判断項目 | 採用した推奨案 | 理由 |
|---|---|---|
| Plane 運用 | `DEV-144` を新規起票して最終確認 v3 を完了管理し、`DEV-112` に最新結果をコメント追記（オープン維持） | 自動検証の最終確認（`DEV-144`）と手動 GUI 操作・実機連続稼働確認（`DEV-112`）の完了責務を分離するため。 |
| 変更範囲 | コード改変は行わず、監査結果と新規発見の死角をレポートへ記録 | 既存 17 テスト全合格かつ実機未切替が主残件であり、ゼロ・スコープクリープ原則に従い最小変更に留めるため。 |
| 出力バイト数制限 | CLI（既定 4,096B）および本レポート本体（8,192B 以内）の双方を厳格遵守 | ログ・要約の肥大化と UTF-8 マルチバイト破損を防止するため。 |

## 4. ユーザー実施手順（`DEV-112` 完了チェックリスト）

1. NordVPN GUI →「設定」→「スプリットトンネリング」でモードを **「選択したアプリのみVPNを使用（`VpnEnabledForApps`）」** へ変更し、VPN 経由にしたいアプリのみ登録（Chrome・Claude 系は登録しない）。
2. Meshnet 不要時は NordVPN GUI で Meshnet をオフにする（`NordLynx` の Metric=5 / 無効 IPv6 DNS 干渉を除去）。
3. 変更後、以下を実行し `ISSUES` が 0 件（`STATUS: PASS` または `WARN` のみ）であることを確認する：
   ```powershell
   python scripts/nordvpn/verify_nordvpn_remote.py --max-bytes 4096
   ```
4. NordVPN 接続状態で Chrome（`claude.ai`）および Lattice Remote Control の 5〜10 分連続稼働を確認し、`DEV-112` を `Done` へ更新する。

## 5. 自己監査（死角・誤爆・取りこぼし・限界）

1. **誤爆（False Positive）**:
   - `scripts/nordvpn/verify_nordvpn_remote.py` L273–277 は `Mode == "VpnEnabledForApps"`（案A 切替済み）であっても、内蔵 `claude-code` が 2 世代（`2.1.355` / `2.1.358`）残存している間は `Multiple claude-code versions detected (2)` の `WARN` を出し続ける。既定終了コードは `0` だが、`--strict` 指定時は案A 切替後でも終了コード `1` となる。
   - `NordLynx` の `Metric <= 10` 警告は、ユーザーが意図的に Meshnet を利用している環境でも発火する。
2. **取りこぼし（False Negative）**:
   - `scripts/nordvpn/verify_nordvpn_remote.py` L83 は WAL モードの `settings.db` を `mode=ro` で開く。`BUILTIN\Users:(RX)` のみの権限環境で NordVPN サービス停止直後に `-shm` が削除され `-wal` のみ残った場合、SQLite の読取専用オープンが失敗する可能性がある。
   - 静的監査のみであり、NordVPN 接続中の実トラフィック経路・Cloudflare Challenge 発生・5〜10 分の連続稼働は未検証。
3. **前提と物理的事実の乖離**:
   - GUI による案A 切替は管理者/ユーザー対話の権限境界外にあるため、自動監査を再実行しても設定自体は変化しない（v2 07:56 JST → v3 11:05 JST で `settings.db-wal` は `2026-12-24 19:27:56` のまま不変）。
