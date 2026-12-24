# NordVPN起因による PCブラウザ・Lattice Remote Control 切断調査レポート

- 作成日: 2026-12-24
- 対象: PCブラウザ（Chrome / `claude.ai`）、Claude Chrome拡張、Lattice Remote Control（Claude Desktop / Claude Code）、NordVPN（Windows版 8.18.3.0）
- 秘匿情報: トークン・セッションID・認証情報・個人IPは全件マスク済み

## 1. 結論

NordVPN のスプリットトンネリングは `VpnDisabledForApps`（選択アプリのみVPN除外）で有効化されているが、**除外リストが 4 アプリ（`Antigravity.exe` / `copilotapp.exe` / `Everything.exe` / `language_server.exe`）のみ**であり、**Chrome および Claude / Lattice 関連実行ファイルが一切除外されていない**ことが主因である。

このため NordVPN 接続中（本日 19:22–21:16、21:31–23:23 JST に接続履歴あり）に Chrome と Lattice Remote Control の通信が NordVPN 共有出口 IP および `NordDNS` 経由となり、Cloudflare チャレンジ（`HTTP 403` / `Cf-Mitigated: challenge`）や `NordDNS` 起動・停止に伴うセッション断が発生し、即座に切断扱い・再接続ループへ陥っていた。

なお、本セッションは非管理者権限（`IsAdmin=False`）であり、`C:\ProgramData\NordVPN\settings.db` の ACL が `BUILTIN\Users:(RX)` のみ、かつ `NordVPN.exe` CLI にはスプリットトンネリング設定コマンドが存在しないため、**設定ファイルの直接書き換えは行わず（権限境界を遵守）、安全な確認範囲で原因を特定した**。現在 NordVPN は切断状態（`VpnState=0`、23:23:08 JST 停止）であり、追加の破壊的変更は行っていない。

## 2. 調査結果（観測事実）

### 2.1 `claude.ai` 到達性・ネットワーク経路
- DNS 解決: `claude.ai` は `A`（IPv4）と `AAAA`（IPv6）の両方を返却。
- IPv4 到達性（非VPN経路 / PowerShell は Antigravity 配下で除外対象）:
  - `https://claude.ai/`（`curl -4`）: `HTTP 403 Forbidden`（`Server: cloudflare`, `Cf-Mitigated: challenge`, `CF-RAY: ...-NRT`）。Cloudflare Bot/Challenge 防護が有効。
  - `https://api.anthropic.com/`（`curl -4`）: `HTTP 404`（TLS 0.098s、正常到達・Cloudflare challenge なし）。
- IPv6 到達性: `curl -6 https://claude.ai/` は名前解決/接続失敗（`code=000`）。
- ネットワークインターフェース:
  - `NordLynx`（Meshnet 常時接続、`100.64.0.0/10`）: `Connected`、**InterfaceMetric=5**、**MTU=1380**、IPv6 DNS に `fec0:0:0:ffff::1..3`（無効な site-local IPv6 DNS）が設定。
  - `イーサネット`: `Connected`、InterfaceMetric=25、MTU=1460、DNS=`1.1.1.1, 1.0.0.1`、デフォルトルート `0.0.0.0/0`。
- 環境変数プロキシ: `HTTP_PROXY` / `HTTPS_PROXY` 未設定。Chrome `Local State` の `proxy` / `dns_over_https` も未設定（`None`）。

### 2.2 Chrome 拡張・Native Host
- 導入済み Claude 拡張: `Claude`（ID: `fcoeoabgfenejglbffodgkkbkcdhcgfn`、v1.0.123）。
- Native Host: `chrome-native-host.exe` が稼働中（`com.anthropic.claude_browser_extension.json` にて同拡張IDを許可）。
- NordVPN ブラウザ拡張: **未導入**（導入済みは `NordPass` v7.14.7 のみ）。
- その他干渉候補: `uBlock Origin Lite`（v2026.1223.54）を導入済み。

### 2.3 Lattice Remote Control（Claude Desktop / Claude Code）
- `~/.claude/sessions/*.json` にて `entrypoint: "claude-desktop"`, `pidDomain: "win32:lattice"` のセッションが複数稼働していることを確認。
- 関連実行ファイルは以下の通り（**バージョン番号・ハッシュを含むパスあり**）：
  1. `C:\Program Files\Google\Chrome\Application\chrome.exe`
  2. `C:\Program Files\WindowsApps\Claude_19.56994.1.0_x64__pzs8sxrjxfjjc\app\claude.exe`（MSIX）
  3. `C:\Users\user\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\claude-code\2.1.355\3a052a0fad0a\claude.exe`
  4. `C:\Users\user\.local\bin\claude.exe`
  5. `C:\Users\user\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude-NativeHost\19.56994.1\chrome-native-host.exe`

### 2.4 NordVPN 設定・サービス状態
- サービス: `nordvpn-service`（Running）、`nordsec-threatprotection-service`（Running）、`NordUpdaterService`（Running）、`norddns`（現在 Stopped、VPN 接続時のみ自動起動）。
- `C:\ProgramData\NordVPN\settings.db`（現行設定）:
  - `SplitTunneling:IsEnabled = True`
  - `SplitTunneling:Mode = VpnDisabledForApps`
  - 登録済み除外アプリ（4件のみ）: `Antigravity.exe`, `copilotapp.exe`, `Everything.exe`, `language_server.exe`
  - `InternetKillSwitch:IsEnabled = False`, `KillSwitch:IsEnabled = False`, `IsLocalNetworkBlockEnabled = False`
- Threat Protection Pro: サービスは常駐しているが、直近ログ（`app-20261223.log`）では `AdBlockerStrategy` / `ThreatProtectionFeatureStrategy` が `Stop` 状態（`no change`）であり、Webフィルタ機能自体は停止中。

## 3. 推奨対策案

### 案A（推奨）: スプリットトンネリングを「選択したアプリのみVPNを使用（`VpnEnabledForApps`）」へ変更
- **理由**: Claude Desktop（MSIX）および内蔵 Claude Code / Native Host は **自動更新のたびに実行ファイルパス（バージョン・ハッシュ）が変わる**。現行の「除外リスト方式（`VpnDisabledForApps`）」では更新のたびに除外が外れて切断が再発する。
- **手順（NordVPN GUI）**:
  1. NordVPN →「設定」→「スプリットトンネリング」を開く。
  2. モードを **「選択したアプリのみVPNを使用」** に切り替える。
  3. VPN を通したいアプリだけを登録する（Chrome・Claude Desktop・Claude Code は登録しない＝常に直通）。
  4. NordVPN 再接続後、Chrome で `claude.ai` および Lattice Remote Control の接続維持を確認する。

### 案B（代替）: 現行モード（`VpnDisabledForApps`）のまま 5 実行ファイルを除外追加
- **手順（NordVPN GUI）**: スプリットトンネリングの除外リストに 2.3 節の 5 実行ファイルを追加する。
- **注意点**: Claude Desktop / Claude Code のアップデート時にパスが変わり、再度 VPN 経由へ戻って切断が再発するリスクがある。

### 補助対策（必要時）
- **NordLynx の Meshnet が不要な場合**: NordVPN の Meshnet をオフにする（`NordLynx` アダプタの Metric=5 / MTU=1380 / 無効 IPv6 DNS の常時干渉を除去できる）。
- **Threat Protection Pro**: NordVPN GUI で Web Protection / Ad Blocker が有効化されていないことを再確認。
- **uBlock Origin Lite**: VPN 除外後も `claude.ai` で不安定な場合のみ、`claude.ai` を許可リストへ追加。

## 4. 自己内省・死角と限界

1. **未検証の境界（VPN 接続中での実機再現テスト）**: 本調査時点で NordVPN は既に切断状態（23:23:08 JST 以降）であり、実行中の他 Claude セッションを中断しないため強制的な VPN 再接続テストは行っていない。設定変更後に NordVPN を接続した状態で 5〜10 分間の連続稼働テストが必要。
2. **誤爆（False Positive）の可能性**: `curl -4 https://claude.ai/` の HTTP 403 は Cloudflare の非ブラウザ UA 判定でも発生する。ただし共有 VPN IP ではブラウザ上でも Cloudflare Challenge / セッション失効頻度が跳ね上がるため、スプリットトンネリング除外が最優先の一次対策となる。
3. **取りこぼし（False Negative）の可能性**:
   - Claude Desktop / Claude Code の子プロセス（例: Node/Python MCP サーバーや別プロファイルの Chrome）が別バイナリ経路で外部通信する場合、案B（ブラックリスト方式）では取りこぼす。案A（ホワイトリスト方式）ならこの取りこぼしを構造的に防げる。
   - `NordLynx` の無効 IPv6 DNS（`fec0:0:0:ffff::1..3`）による名前解決遅延は、VPN 切断中でも Meshnet 有効時は残存する。
