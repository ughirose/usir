# 原稿データの置き方（規約・短版）

ロードマップ v2 ステップ1（2026-11-27）。ビューア（`scripts/viewer/build_viewer.py`）と診断を、原稿を壊さず・取り違えずに使うための置き方。

## 1. 1 場面 = 1 ファイル
- 1 つの場面を 1 つのテキストファイル（UTF-8、改行 LF）にする。ファイル名は `NNN_<場面の短い名>.txt`（NNN は 3 桁の通し番号、飛び番号を許す。例: `010_湯槽.txt`、間に挿入する時は `015_...`）。
- 作品フォルダ直下に場面ファイルを並べる。作品全体を 1 ファイルにまとめた版は、読み込み用に連結して生成する（手で編集しない）。
- 理由: 場面を差し替え・挿入・削除しても、他の場面の診断結果と場面注釈（キャッシュの鍵は場面本文のハッシュ）が無効にならない。変更した場面だけが再計算の対象になる。

## 2. 確定稿と下書きを分ける
```
<作品>/
  final/      確定稿の場面ファイル。診断・ビューアはここだけを読む
  drafts/     下書き・別案。診断・ビューアは読まない
  notes/      メモ（任意）
```
- 下書きを確定稿にする時は、`drafts/` から `final/` へファイルを移す（コピーではなく移動。同じ場面が二重に存在しない状態を保つ）。
- 確定稿の場面を書き換える前に、元のファイルを `drafts/` に残すかどうかを作者が決める。ツールは自動では移動も削除もしない。

## 3. 設定台帳（人物・場所・事実）
- 台帳に入るのは作者が登録した事実だけ。ビューアの「設定台帳」タブは、現時点では場面注釈から読み取った記録を表示する（作者登録とは区別して表示する旨を画面に明記している）。
- 台帳は原稿ファイルと別のファイルに置く（原稿フォルダの `ledger.json`）。原稿本文には書き込まない。
- 閲覧画面の「編集」タブ（`python scripts/viewer/viewer_cli.py serve <作品ID> --ledger <台帳YAML>` で開く）は、起動時に指定した台帳YAML（characters.yaml 寄生形式）だけに書き戻す。保存直前の内容は `<台帳ファイル名>.bak` に残す。原稿ファイルには書かない。

## 4. 公開テキストで試す時
- 公開テキスト（青空文庫など）だけを使う。未公開の原稿は、このリポジトリに置かない。
- 内蔵 9 作品以外を開く手順（2026-12-09 に『初恋』『薤露行』『仮装人物』で実施。取り込み用のコマンドは無く、手作業）:
  1. 作業用フォルダ `<root>/<作品ID>/` を作り、本文を `text.txt` として置く（青空文庫の整形済みテキスト。改行は CRLF のままでよい）。
  2. 空の人物リスト `[]` を書いたファイルを用意し、`nishiki diagnose text.txt --format json --scene-split auto --characters <空の人物リスト> > diagnose.json` を実行する。`--characters` を付けないと `nishiki.diagnose/2` になり、ビューアが要る `span_candidates` が出ない。
  3. 同じフォルダに `annotations.json` と `characters.json` を、どちらも中身 `[]` で置く（場面注釈なし。物語構造タブの登場人物・移動は空になる）。
  4. `python scripts/viewer/viewer_cli.py serve <作品ID> --data-root <root>` で開く。`<root>/<作品ID>/characters.yaml` が無ければ空の台帳が作られ、編集タブから人物・伏線・設定項目を登録できる。
- 内蔵 9 作品以外は、ページ見出しが作品 ID になる（`build_viewer.TITLES` に無いため）。

## 5. 場面番号の基数と見本HTML
- 画面（ビューア、設定台帳、影響タブ）の場面番号は 1 始まり。
- `diagnose.json` と `measure*/items.json` の `scene`、items.json の指摘文・抜粋ラベル、それを写した判定シート（`rejudge_prep_*`、`measure_H`、`rejudge_inherit/residual_*`）は 0 始まり。
- 対応は「画面の番号 = items.json・判定シートの番号 + 1」。items.json は判定済みの正解鍵なので書き換えない。
- 現行の見本は `sample_nihyakutoka_v4_foreshadowing.html`。テストが現行出力との全体一致を確認する。表示を変えた時は次で作り直す（改行は LF）。
  `python scripts/viewer/build_viewer.py 000148_000751 docs/viewer/sample_nihyakutoka_v4_foreshadowing.html --ledger docs/viewer/sample_nihyakutoka_ledger.yaml --stale-scenes 5`
- `sample_nihyakutoka.html`、`_v2`、`_v3` は作成当時の記録で、更新しない。指摘タブの指摘文・抜粋ラベルは 0 始まりのまま。
