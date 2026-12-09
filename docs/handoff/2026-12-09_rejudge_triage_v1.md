# usir 93件再判定 人手判定の負荷削減（同一の問いの束ね）v1（2026-12-09）

## 1. 結論

改行修正で抜粋が変わった 93 件（68 グループ）について、判定者への入力（指摘文＋抜粋）が完全に同じ項目を機械的に束ねた。**人が答える問いは 93 → 75（複写 18 件）、読む抜粋は 68 グループ（各 1 回）**。複写の根拠は項目ごとに判定入力の SHA-256 として記録した。判定（verdict の新規決定）は行っていない。AI にも判定させていない。較正値・閾値・判定ロジック・既存の items/batches/answers は変更していない。

## 2. 切り分けの規則と根拠

- 判定者が見るのは `{id, claim, context}` だけ（`scripts/viewer/measure/JUDGE_PROMPT.md` 手順 1。batches の項目キーも id・claim・context の 3 つ）。規則名・スコア・ref は見ない。
- 同値の定義: 指摘文、および抜粋の全ブロックの（見出し, 本文）が、CRLF→LF の正規化だけをした後で完全一致する。正規化は `rejudge_inherit.py` の `normalize` と同じ。
- 代表: 項目の並び（measure → measure_E、id 順）で最初の項目。人はこの項目にだけ答える。他は `role: copy`、`copied_from`、`reason: identical_judge_input` として記録する。
- 内訳: 複写 18 件はすべて `presence_unconfirmed`（S3、『二百十日』）。7 組あり、組の大きさは 7・5・4・3・2・2・2。例: I060 / I064 / I066 / I081 / I084 は場面14・『碌さん』で同じ問い。`ref` は `cand_presence#14:19`・`#14:25` などで、違うのは台詞の行番号だけ。他の規則（move_destination_mismatch 9、place_conflict 3、awase_detachment 16、awase_irony 4、control 16、pov_contamination 15）は複写 0。
- 他の判定済み項目からの継承も調べたが、該当は 0 件。判定時点の batches（measure 318a6d4、measure_E f40907c、batches_A、batches_pos の計 151 件）に、新抜粋と一致する抜粋は 1 件も無かった。

## 3. 成果物（いずれも新規ファイル）

- スクリプト: `scripts/viewer/rejudge_dedup.py`
  - `build`: 問いの割り当て、判定シート、回答テンプレートを出力する。
  - `verify`: シートの抜粋・指摘文を items.json と文字単位で照合し、複写の各組で判定入力の SHA が一致するかを確認する。不一致があれば終了コード 1。
  - `apply --answers <file>`: 人の回答を検証し、93 件に展開する。検証で落とすのは、欠け、不正な verdict・confidence、未知の id、重複、複写先の食い違いの回答。
- 割り当ての記録: `scripts/viewer/rejudge_inherit/dedup_20261209.json`。項目ごとに question、role、copied_from、reason、judge_input_sha256、ref、rule、stratum、excerpt_group を持つ。
- 判定シート（盲検）: `scripts/viewer/rejudge_inherit/dedup_sheet_20261209.md`
  - G01〜G68 の各グループで抜粋を 1 回だけ載せ、その下に問い（Q01〜Q75）と空欄の回答 JSON を置いた。
  - 複写先は問いごとに明記した。
  - 旧判定・規則名・スコアは載せていない。
- 回答テンプレート: `scripts/viewer/rejudge_inherit/dedup_answers_template_20261209.json`。measure 37 問、measure_E 38 問。
- テスト: `python/tests/test_viewer_rejudge_dedup.py`（13 件）。先に書き、モジュールが無い状態で失敗することを確認してから実装した。

## 4. 検証

- 実データ:
  - `build` の結果は、総数 93、問い 75、複写 18、抜粋グループ 68。グループ番号は `result_20261205.json` の excerpt_group と全件一致した（一致しなければ停止する作り）。
  - `verify` は誤り 0 件、終了コード 0。
- verify の検出力:
  - シートの G01 の抜粋を 1 文字書き換えると、G01 に属する 2 件の不一致を報告し、終了コード 1 を返した。元に戻すと 0 に戻った。
- apply:
  - 空欄テンプレートは verdict 不正で拒否した。
  - 複写先の I064 に代表 I060 と違う回答を加えると、conflict で拒否した。
  - 合成回答（全問 unclear/1。動作確認用で、コミットしていない）は 93 件に展開され、うち 18 件が `copied_from` 付きの複写になった。
- 既存生成物の不変:
  - `rejudge_inherit.py --date 20261205` を再実行した。既存の `result_20261205.json` と `residual_20261205.md` との差分は改行コード（CRLF）だけで、`git diff --ignore-cr-at-eol` は空だった。再実行で生じた作業ツリーの変更は復元した。
- Python テスト全体（Windows、`PYTHONUTF8=1 uv run --with pyyaml pytest tests/ -p no:cacheprovider`、短い `--basetemp`）:
  - 変更前（origin/main 397cca8、新テスト除外）: 973 passed / 0 failed / 32 skipped。
  - 変更後: 986 passed / 0 failed / 32 skipped。増加の 13 件は新テストで、すべて合格。テスト実行による追跡ファイルの変更は無し。
  - 12-05 の報告にあった既存の失敗 7 件は、今回の環境では再現しなかった（原因は未調査）。

## 5. 限界・未検証

- 複写先は台詞の行（`ref`）が違う項目。判定手順では判定者は ref を見ないため、同じ問いとして扱った。どの台詞行かを区別して判定したい場合は、この束ねを使わず 93 件を個別に判定する必要がある（`dedup_*.json` の role を無視すればよい）。
- 削減は 18 件に留まる。残る 75 問はすべて判定入力が互いに異なり、機械的な同値では減らせない。
- 方針を根拠にした保留（DEC-145 の pov_contamination 15 件など）は、ユーザーの判断により扱っていない。
- 人による実際の判定は未実施。apply は合成データでしか動かしていない。

NEXT: 判定シート `dedup_sheet_20261209.md` の 75 問を人が判定し、`apply` で 93 件に展開する。担当と時期は Yuji の判断。
