# NordVPN起因切断調査 結果回収・残件修正レポート v2 (2026-12-25)

Plane: `DEV-126`（`DEV-112` フォローアップ） / ブランチ: `feat/nordvpn-remote-v2` / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル検証のみ） / 秘匿情報: トークン・個人IPは全件マスク済み

## 1. 結論

1. **v1（2026-12-24）の結果回収で検出した未反映・運用ギャップ 4 件を修正した**:
   - **Git / Drive 未反映の解消**: v1 レポート（`docs/reports/2026-12-24_nordvpn_remote_v1.md`）が `phase2/gold-audit` に未追跡のまま放置され、`origin/main` 未コミットかつ Drive `Claude-Sync/inbox` 未アップロード（`DEV-112` 記載リンク切れ）だったため、v1・v2 の双方を `main` と Drive `Claude-Sync/inbox` へ同期した。
   - **自動更新によるパス陳腐化の実測証拠**: v1 調査から 24 時間以内に内蔵 `claude-code` が `2.1.355\3a052a0fad0a\claude.exe` から `2.1.358\30b9c0b19dc4\claude.exe` へ自動更新されていた。これにより、案B（`VpnDisabledForApps` 除外リスト方式）は翌日には陳腐化することが実測で裏付けられ、**案A（`VpnEnabledForApps` 選択アプリのみ VPN 使用）が構造的に必須**と確定した。
   - **読取専用・バイト上限付き検証スクリプトの追加**: GUI 設定変更後の状態とシークレット漏洩を自動検証する `scripts/nordvpn/verify_nordvpn_remote.py` と回帰テスト 17 件（`python/tests/test_nordvpn_remote.py`）を追加した。`--max-bytes`（既定 `4096` バイト）で UTF-8 マルチバイト文字を破壊せず出力を厳格制限し、`settings.db` 内 `StartupArgs` に含まれる `--csrf_token` 等を自動マスクする。
2. **現行 PC の NordVPN 設定自体は未変更（手動 GUI 操作待ち）**:
   - 権限境界（`IsAdmin=False`、`C:\ProgramData\NordVPN\settings.db` は `BUILTIN\Users:(RX)` のみ）を遵守し、設定ファイルの直接改変は行っていない。
   - 現時点（2026-12-25 07:56 JST）の実機監査結果は `STATUS: FAIL`（`Mode=VpnDisabledForApps`、登録 4 アプリのまま、検出した Chrome/Claude 系 6 バイナリがすべて未除外、`settings.db-wal` 最終更新 `2026-12-24 19:27:56`）。`DEV-112` は手動 GUI 切替と VPN 接続下 5〜10 分の連続稼働確認が完了するまでオープン維持とする。

## 2. 回収結果・実測データ（全数計上）

| 検証項目 | 実測結果 | 備考 |
|---|---|---|
| `pytest python/tests/test_nordvpn_remote.py -v` | **17 passed / 0 failed**（5.76s、rc=0） | UTF-8 境界（0〜128B）、シークレットマスク、案A/案B 判定、CLI バイト上限 |
| 実機監査（Text、`--max-bytes 4096`） | `STATUS: FAIL`（rc=1、**1,489 bytes** <= 4,096B） | 6/6 バイナリ未除外、`claude-code` 2世代（`2.1.355` / `2.1.358`）検出 |
| 実機監査（JSON、`--max-bytes 2048`） | `STATUS: FAIL`（rc=1、**85 bytes** <= 2,048B） | 超過時は有効な要約 JSON へ自動縮退 |
| 実機監査（Text 厳格上限、`--max-bytes 256`） | **255 bytes** <= 256B（有効 UTF-8） | トークン非混入確認済み |
| `claude.ai` 到達性（非VPN・IPv4 / IPv6） | IPv4: `HTTP 403`（`Cf-Mitigated: challenge`）、IPv6: `code=000`（名前解決失敗） | `api.anthropic.com` IPv4 は `HTTP 404`（正常到達、CF challenge なし） |
| `NordLynx`（Meshnet）状態 | `Connected`、Metric=5、MTU=1380(IPv4)/1420(IPv6) | IPv6 DNS `fec0:0:0:ffff::1..3` 残存、`norddns` は `Stopped` |

## 3. 自律判断・推奨案の採用理由

| 判断項目 | 採用した推奨案 | 理由 |
|---|---|---|
| 対策方針 | 案A（`VpnEnabledForApps` ホワイトリスト）を唯一の恒久解として監査基準化 | 24時間以内の `claude-code` 自動更新（`2.1.355` → `2.1.358`）で案Bの破綻が実測されたため。 |
| Plane 運用 | `DEV-126` を新規起票して本作業を完了管理し、`DEV-112` に結果・検証コマンドをコメント追記（オープン維持） | GUI 操作を伴う実設定変更（`DEV-112`）と、結果回収・ツール整備（`DEV-126`）の完了条件を分離するため。 |
| 出力バイト数制限 | `--max-bytes`（既定 4096B）を CLI 必須仕様とし、レポート本体も 8192B 以内に収める | ログ・要約の肥大化と UTF-8 文字化けを構造的に防止するため。 |
| v1 レポート扱い | `2026-12-24_nordvpn_remote_v1.md` も `main` と Drive `Claude-Sync/inbox` へ同時反映 | `DEV-112` の参照先不整合（リンク切れ）を解消するため。 |

## 4. ユーザー実施手順（`DEV-112` 完了のための残作業）

1. NordVPN GUI →「設定」→「スプリットトンネリング」でモードを **「選択したアプリのみVPNを使用（`VpnEnabledForApps`）」** へ変更し、VPN 経由にしたいアプリのみ登録（Chrome・Claude 系は登録しない）。
2. Meshnet 不要時は NordVPN GUI で Meshnet をオフにする（`NordLynx` の Metric=5 / 無効 IPv6 DNS 干渉を除去）。
3. 変更後、以下を実行し `STATUS: PASS`（または Meshnet 維持時は `WARN` のみ、`ISSUES` なし）を確認する：
   ```powershell
   python scripts/nordvpn/verify_nordvpn_remote.py --max-bytes 4096
   ```
4. NordVPN を接続した状態で Chrome（`claude.ai`）と Lattice Remote Control の 5〜10 分連続稼働を確認し、`DEV-112` を `Done` へ更新する。

## 5. 自己監査（死角・誤爆・取りこぼし・限界）

1. **誤爆（False Positive）**:
   - `verify_nordvpn_remote.py` は `NordLynx` が `Connected` かつ `Metric <= 10` の場合に `WARN` を出す。ユーザーが意図的に Meshnet を利用している場合でも警告が出る（ただし既定終了コードは `0` のため `--strict` を付けない限り阻害しない）。
   - `redact_sensitive()` は主要公共 DNS（`1.1.1.1` / `1.0.0.1` / `8.8.8.8` / `8.8.4.4`）以外の IPv4 を一律 `<REDACTED_IP>` へ置換するため、将来の診断で特定ローカル IP 比較が必要な場合は生値が見えない。
2. **取りこぼし（False Negative）**:
   - `discover_target_binaries()` は標準インストール先（`Program Files\Google\Chrome`、`WindowsApps\Claude_*`、`LocalAppData\Claude-Data`、`~/.local/bin`）を探索する。ポータブル版ブラウザや別プロファイル/別ドライブ配置、Node/Python 子プロセス経由通信は検出対象外となる（案A ホワイトリスト運用であれば構造的に影響を受けない）。
   - `verify_nordvpn_remote.py` は設定 DB とインターフェース状態の静的監査であり、NordVPN 接続中の実トラフィック経路や Cloudflare Challenge 発生有無までは自動再現しない（VPN 接続中 5〜10 分の実機稼働確認が別途必要）。
3. **前提と物理的事実の乖離**:
   - v1 時点では「自動更新でパスが変わるリスクがある」という理論的懸念だったが、実機では 24 時間以内に実際に `2.1.355` → `2.1.358` へ変化していた。また `settings.db` の `StartupArgs` に生トークン（`--csrf_token`）が平文保存されている事実が今回判明したため、読取時にフィールド除外＋正規表現マスクの二重防御を入れた。
