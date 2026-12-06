# 閲覧画面の編集UI＋CLI配線 (2026-12-06, 記入者: Claude Code)

指示: Claude-Sync/inbox `2026-12-06_viewer_edit_ui_pack_v1.md`。ブランチ `feat/viewer-edit-ui`（ワークツリー `C:\dev\usir-viewer-edit`、origin/main 3960394 から作成）。

## 決定事項
- 書き戻し方式: 標準ライブラリ `http.server` のローカルサーバ（127.0.0.1 のみ）＋操作単位のパッチ。ブラウザは upsert/delete の操作だけを POST `/api/ops` に送り、サーバ（`scripts/viewer/ledger_edit.py` `apply_ops`）が YAML 全体に適用する。編集画面が扱わないフィールド（dependsOn / stateIntervals / scenePremises / 未知キー）と candidate / rejected の項目はそのまま残る。台帳パスは起動時に固定し、ブラウザからは選べない。
- 全操作を検証してから一括適用する（1件でも不正なら何も書かない）。検証: id 形式（半角英数字・-・_）と全種別での一意性、state∈open/resolved/shelved、category 列挙、status∈confirmed/candidate/rejected、場面番号 1..場面数、回収場面≧仕込み場面、回収済みなら回収場面必須、relatedCharacterIds が台帳の人物を指すこと。dependsOn から参照されている項目の削除は実行し、注意文（cautions）を返す。
- YAML 保存は PyYAML のまま（依存追加なし）。先頭コメントブロックは原文保持。書式（引用符は二重、場面番号リストは `[16, 17]`、トップレベル項目間の空行、`  - id:` の字下げ）を手書き台帳に合わせた。サンプル台帳を無変更で保存し直すとバイト一致する（テスト `test_noop_save_is_byte_identical`）。先頭以外のコメント行は保存で失われるため、ある場合は編集タブに行数を表示する。保存前に `<名前>.bak`、一時ファイル→`os.replace`、書き出し内容を読み戻して同一か確認してから置換。
- 既定の静的出力は不変。`build_viewer.build(..., editable=True)` のときだけ `viewer_editor.inject_editor` が第4タブ「編集」・台帳JSON・編集JSを差し込む。参照 `docs/viewer/sample_nihyakutoka_v4_foreshadowing.html` とその比較テストは無変更。
- CLI: 新規 `scripts/viewer/viewer_cli.py`（argparse サブコマンド。既存の `python scripts/viewer/<name>.py` 直叩き＋argparse の流儀に合わせた）。
  - `build <作品ID> <out.html> [--ledger] [--data-root] [--stale-scenes]` … build_viewer.py と同じ静的出力（テストで一致確認）
  - `serve <作品ID> [--ledger] [--port 8765] [--no-browser]` … 生成→配信→ブラウザを開くを1コマンドで。GET ごとに台帳から再生成。
- サーバの防御: Host が 127.0.0.1/localhost:<port> 以外は 403、POST は Origin 必須かつ自サーバのみ、Content-Type application/json 必須、本文 1MB 上限。単一スレッド（build() がモジュールグローバルを書き換えるため）。保存後の再生成に失敗したら .bak から戻す。
- 編集UI: 左に人物／伏線スレッド／設定項目の一覧（絞り込み付き、candidate/rejected も表示）、右に入力フォーム（概要・メモは全幅 textarea、入力欄は font-size 1rem / padding 8px）。保存・削除・取消は同じパネル。削除は2回押し（確認ダイアログを使わない）。保存後は再読込して編集タブとメッセージを復元。700px 以下は1段組。ファイルとして開いた場合は保存ボタンを無効化して理由を表示。

## 検証結果（実測）
- ビューア関連（test_viewer_*.py, test_ledger_structure.py, test_dryrun_*.py, test_sensor_runner*.py、`PYTHONUTF8=1`、システム Python 3.12、`--basetemp=C:/t/...`）: 変更前 122 passed / 9 skipped → 変更後 143 passed / 9 skipped（+21 は新規 `python/tests/test_viewer_edit.py`）。指示書の目安 100/9 は旧件数で、origin/main 時点で 122/9 だった。
- 全体 `python/tests`: 変更前 818 passed / 27 skipped / 4 failed → 変更後 839 passed / 27 skipped / 4 failed。失敗4件は変更前と同一（test_phase_d_usir_forge.py の2件、v5/test_b11_gate3a_and_f14_parity.py、v5/test_gate3a_scene_scale.py）。本変更とは無関係（未調査）。
- 一周の実機確認（内蔵ブラウザ、サンプル台帳を scratchpad にコピーして使用、未公開原稿は不使用）: serve 起動→編集タブで伏線追加（fs-rokusan-beer）・ラベル修正（fs-rokusan-nail）・削除（fs-keisan-kazoku）→各保存後に再読込で設定台帳タブに反映（伏線 11件：未回収 7→8、回収済み 3→2）→YAML 差分は3操作分のみ→`viewer_cli.py build` で静的再生成し反映確認（foreshadowing stats total 11 / open 8 / resolved 2 / shelved 1）。390px 幅で1段組・入力欄幅 324px を確認。

## 未完了
- dependsOn / stateIntervals / scenePremises の編集UIは無い（保持のみ）。
- 伏線の付け替え（別人物への移動）と、既存項目の id 変更は不可（dependsOn 参照を壊さないため）。
- `python/pyproject.toml` に pyyaml が無い問題は未対応（既知。`uv run` では `--with pyyaml` が必要）。
- 先頭以外の YAML コメントは保存で失われる（表示で知らせるのみ）。
- 新規項目のキー順は id, label, state, keywords… の固定順で、手書きの並びとは異なる場合がある。

## 次の一手
- 実際の作業台帳（公開テキスト）で `python scripts/viewer/viewer_cli.py serve <作品ID> --ledger <台帳>` を日常利用し、不足操作（dependsOn 編集、伏線の付け替え）の要否を決める。
