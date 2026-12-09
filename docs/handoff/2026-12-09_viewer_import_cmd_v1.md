# ビューア取り込みコマンド v1（2026-12-09, 記入者: Claude Code）

## 1. 結論
- `python scripts/viewer/viewer_cli.py import <本文.txt> --data-root <root> [--serve]` を追加した。手作業の4手順（本文配置 → 空の人物リストで `nishiki diagnose` → 空の注釈・人物 → `serve`）を1コマンドで置き換える。
- 公開3作品（『初恋』『薤露行』『仮装人物』）で、コマンドの出力（`text.txt`・`diagnose.json`）は手作業の出力とバイト単位で一致した。確定カードは前回と同じ6件・同じ行（L27・L115・L50・L54・L574・L2002）。
- 『初恋』で `import --serve` の1コマンドから、閲覧（5タブ）・編集（人物の追加・名前の修正・伏線の追加と削除・範囲外入力の拒否）まで実ブラウザ（Playwright Chromium）で通した。ページエラー0、幅1280・390（ダーク）で横はみ出し0。
- テスト `python/tests/test_viewer_import.py` を追加（23件＋実バイナリ1件）。変更前のコードでは23件失敗、変更後は全件合格。実バイナリ版（`NISHIKI_BIN` 指定時のみ）も合格。
- 較正値・閾値・判定ロジック、`build_viewer.py`・`build_items.py` は変更していない。変更は `viewer_cli.py`（取り込みの入口）と文書だけ。

## 2. 実装と検証

### 2.1 コマンドの動作
| 項目 | 内容 |
|---|---|
| 書くもの | `<root>/<作品ID>/` に `text.txt`・`diagnose.json`・`annotations.json`（`[]`）・`characters.json`（`[]`） |
| diagnose | `nishiki diagnose text.txt --format json --scene-split auto --characters characters.json`。出力はそのまま保存。`nishiki.diagnose/3` 以外・`scenes` か `span_candidates` が無い出力は拒否 |
| nishiki の場所 | `--nishiki` → 環境変数 `NISHIKI_BIN`（`scripts/sensor_runner` と同じ名前）→ PATH 上の `nishiki` |
| 文字コード | 既定 UTF-8。`--encoding cp932` で Shift_JIS も可。`text.txt` は UTF-8、先頭 BOM は外す、改行は元のまま |
| 作品ID | 既定は本文ファイル名。英数字・かな漢字・`_`・`-` のみ（`..`・`/`・`.` 始まりは拒否） |
| 失敗時 | `<root>` 内の一時フォルダで作り、閲覧ページを一度生成できてから所定の場所へ移す。失敗時は作品フォルダが元のまま。日本語メッセージ・終了コード2・トレースバックなし |
| 既存データ | `--force` の時だけ作り直す。台帳 `characters.yaml` は常に書き換えない |
| `--serve` | 取り込み後にそのまま `serve`（`--port`・`--no-browser` 可）。台帳が無ければ空の台帳を作る（前回の修正2） |
| タイムアウト | nishiki は 600 秒で打ち切る |

### 2.2 公開テキストでの実測
本文は `C:\dev\usir\data\aozora_cache` から読み取りでコピーした（共有チェックアウトは変更なし）。nishiki は `C:\dev\nishiki-mainint\target\release\nishiki.exe`（ファイル日時 2026-12-07 10:50、ビルド元コミットは未確認）。

| 作品（キャッシュ名） | 場面 | 取り込み時間 | 手作業との一致 | 確定カード（行） |
|---|---|---|---|---|
| 『初恋』（heldout3_001083_042290） | 23 | 0.11 秒 | text・diagnose 一致 | 2（L27・L115、閉じ忘れ） |
| 『薤露行』（heldout_000148_000769） | 25 | 0.12 秒 | 一致 | 2（L50・L54、余分な閉じ括弧） |
| 『仮装人物』（heldout3_000023_001699） | 267 | 1.66 秒 | 一致 | 2（L574 行頭で次の「・L2002 閉じ忘れ） |

候補・観察・再結合除外・pov 休眠はいずれも0件（注釈なしのため）。Shift_JIS に変換した『薤露行』を `--encoding cp932` で取り込んだ結果も、UTF-8 版とバイト単位で一致した。

### 2.3 通し操作（『初恋』、`import --serve --no-browser --port 8791`）
| 段階 | 結果 |
|---|---|
| 取り込み・起動 | 1コマンドで取り込み → 空の台帳作成 → 配信。表示メッセージ3行（取り込み・台帳作成・URL） |
| 物語構造 | 23場面 |
| 自動診断の指摘 | 確定カード2件、印（mark）2件 |
| 編集：人物追加 | `watashi`（自分）を保存 → 台帳に反映、保存メッセージ表示 |
| 編集：伏線追加 | 語「稽古」・仕込み場面2 → 設定台帳タブにスレッド1件、言及6場面（場面1〜19）の抜粋、棚卸しリスト表示 |
| 編集：修正 | 人物名を「僕」に変更 → 台帳に反映 |
| 編集：不正入力 | 仕込み場面999 → 「仕込み場面 は 1〜23 の範囲で入力してください（999）」、台帳はバイト単位で不変 |
| 編集：削除 | 伏線を削除（2回押し）→ 台帳から消えた |
| 影響試算 | タブ表示 |
| 幅390・ダーク | 5タブとも横はみ出しなし |
| 全体 | ページエラー0、U+FFFD なし |

CLI の失敗系（実コマンドで確認）: 再取り込み（`--force` なし）→ 拒否・終了コード2。`--force` → 作り直し、台帳の SHA-256 不変。UTF-8 で読めない本文 → `--encoding cp932` を案内。nishiki 不在・パス誤り → 案内付きで停止、`<root>` は作られない。作品ID `../x` → 拒否。`NISHIKI_BIN` のみ指定 → 取り込み成功、一時フォルダは残らない。

### 2.4 テスト
- `python/tests/test_viewer_import.py`: 代役 nishiki（Python スクリプトを .cmd / sh で包む）を実際の subprocess 経路で呼ぶ。4ファイルの内容、CRLF の保持、nishiki に渡す引数（`--characters`・`--scene-split auto`・`--annotations` なし）、`--force` と台帳保持、nishiki 失敗・JSON 以外・`/2` 出力・ページ生成失敗で何も残らないこと、文字コードと BOM、作品ID、nishiki の探索順、CLI の日本語メッセージ、`--serve` の引き渡し、スクリプトとしての起動。
- 変更前のコード: 23 failed / 1 skipped。変更後: 23 passed / 1 skipped。`NISHIKI_BIN` 指定時: 24 passed。
- ビューアのテスト（`-k viewer`）: 155 passed / 3 skipped。
- ハーネス（`python scripts/harness.py test:py`）1回目: 954 passed / 1 failed / 32 skipped。失敗は `test_step1_sensor_eval.py::test_speaker_recheck_work_audit_mode_filtering_rejection_and_zero_leakage` で、`elapsed_sec` が 0.001 と 0.0 で食い違った（経過時間の比較）。この変更とは無関係のファイルで、単独再実行は3回とも合格。2回目の結果は §2.5。

### 2.5 ハーネス2回目
- 955 passed / 32 skipped、失敗0、終了コード0（前回 main 時点の 932 passed / 31 skipped から、新規 23 passed / 1 skipped 分の増加）。

## 3. 残件・NEXT
- 取り込んだ作品のページ見出しは作品ID のまま（`build_viewer.TITLES` に無いため）。題名を渡すオプションは作っていない（表示の変更になるため今回の範囲外）。
- 場面注釈は空のまま。物語構造タブの登場人物・移動は空で、人物は編集タブで手で登録する。
- 前回からの磨き込み項目（ダーク配色の印のコントラスト 2.43、棚卸し表の列幅など）は未着手。
- 実機スマートフォン、Chromium 以外、印刷、既定ブラウザの自動起動（`--no-browser` なし）は未確認。macOS / Linux での代役 nishiki（sh ラッパー）のテストは未実行（Windows のみで実行）。
- `test_step1_sensor_eval.py` の経過時間比較は時刻に依存して失敗することがある（このレーンでは触っていない）。
- NEXT: ダーク配色の印の色を直すか、取り込み時に題名を付けられるようにするかを決める。
