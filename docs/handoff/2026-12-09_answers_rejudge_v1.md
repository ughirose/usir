# usir 判定結果（answers / results.json）の古い抜粋問題 準備〜適用 v1（2026-12-09）

## 1. 結論

改行修正（117dd7b）で抜粋が変わったのに、判定結果のファイル（`answers/*.json`、`results.json`）は古い抜粋への判定のまま残っていた。これに対して、各項目の回答が「現行と同じ指摘文＋抜粋に対して出されたか」を機械的に照合する仕組みを作り、main に適用した。

- 現行の抜粋に対して有効な回答は、measure の 48 件（answers 44、answers_A 4）。
- 人の判定待ち（保留）は 93 件（measure 55、measure_E 38）。これは前回の判定シートの 75 問と完全に対応する（複写 18 件）。人が答える問いは 75 が最小で、これより減らす機械的な根拠は無い。
- 現行の集計は新しい `results_current.json` に出した。旧 `results.json` と `answers/` は旧測定の記録として変更していない。
- 判定はしていない。AI にもさせていない。較正値・閾値・判定ロジック、`aggregate.py` は変更していない。

対象の範囲: worldcraft-workspace・plotailor の origin/main には answers/ も results.json も無い（`git ls-tree` で確認）。判定結果のファイルは usir の閲覧画面の計測データ `scripts/viewer/measure`、`measure_E` にだけあるため、これを対象とした。

## 2. 照合の結果（全 189 回答）

各回答について、判定者が読んだ入力（その answers ディレクトリを最後に変えたコミット時点の batches の claim＋context）と、現行 items.json の claim＋context を、判定入力の SHA-256（`rejudge_dedup.judge_input_sha`、CRLF→LF）で比べた。

| 回答の置き場所 | 判定時のコミット | 回答数 | 現行と同一 | 古い抜粋 |
|---|---|---:|---:|---:|
| measure/answers | 318a6d4 | 103 | 44 | 59 |
| measure/answers_A（quote_bracket 再判定） | a81b385 | 4 | 4 | 0 |
| measure_E/answers | f40907c | 38 | 0 | 38 |
| measure/answers_pos（陽性対照） | 318a6d4 | 6 | 対象外（items.json に項目が無い） | — |

- 機械的に解消した 4 件:
  - 対象は measure の I009、I011、I012、I013（『草迷宮』quote_bracket）。
  - answers/ の判定は古い抜粋に対するものだが、answers_A に現行と同一入力での再判定がある。そこで answers_A を採用した。
  - 旧 `aggregate.py` は answers/ だけを読むため、旧 results.json ではこの 4 件に古い判定が入っている。
- 保留 93 件の層別:
  - measure は S1 9、S2 8、S3 30、C 8。
  - measure_E は S1 20、S2 10、C 8。
  - 全件が `rejudge_inherit/dedup_20261209.json` の問いに一致した。一致しない保留があれば停止する作りで、停止は 0 件だった。

## 3. 現行の集計（results_current.json、有効な回答のみ。式は aggregate.py と同一）

| セット | 層 | 旧 results.json の n | 現行の有効 n | real | unclear | 保留 |
|---|---|---:|---:|---:|---:|---:|
| measure | S1 | 35 | 26 | 0 | 0 | 9 |
| measure | S2 | 24 | 16 | 0 | 0 | 8 |
| measure | S3 | 30 | 0 | — | — | 30 |
| measure | C | 14 | 6 | 0 | 0 | 8 |
| measure_E | 全層 | 38（回答の一覧のみ） | 0 | — | — | 38 |

旧 `results.json` の S1「0/35」のうち、現行の抜粋で裏づけがあるのは 0/26 まで。残り 9 件は人の判定待ち。measure_E（『弟子』S1 0/20）は、現行の抜粋で裏づけのある回答が 0 件になった。

## 4. 仕組み（新規ファイル）

- `scripts/viewer/answers_rejudge.py`
  - `status`: 項目ごとに採用する回答を決める。優先順は answers_rejudge（人の再判定）→ answers_A → answers で、判定入力が一致した最初のものを採用する。どれも一致しなければ保留にする。出力は次のとおり。
    - `scripts/viewer/answers_rejudge/status_20261209.json` と `.md`（項目ごとの状態、採用元、不一致で外した元、問い番号、現行入力の SHA）
    - 各セットの `results_current.json`
  - `apply --expanded <file>`: `rejudge_dedup.py apply` で 93 件に展開した人の回答を受け取り、判定入力の SHA を添えて `<set>/answers_rejudge/rejudge_<date>.json` に書く。その後 status を出し直す。保留以外への回答、欠け、重複は拒否する。
- `python/tests/test_viewer_answers_rejudge.py`（7 件）。先に書き、モジュールが無い状態で失敗することを確認してから実装した。中身は次のとおり。
  - 採用規則
  - 優先順
  - 保留
  - 「aggregate.py と同じ式で answers/ を全部入れると、コミット済みの results.json と完全一致する」
  - apply の拒否条件
- 人の作業の流れ（AI は介在しない）:
  1. `rejudge_inherit/dedup_sheet_20261209.md` の 75 問に記入する。
  2. `python scripts/viewer/rejudge_dedup.py apply --answers <記入済み>` で 93 件に展開する。
  3. `python scripts/viewer/answers_rejudge.py apply --expanded scripts/viewer/rejudge_inherit/answers_expanded_<date>.json` を実行する。

## 5. 検証

- 実データ: `status` の結果は §2・§3 のとおり。
- 準備から適用までの通し（合成回答、全問 unclear/1。コミットしていない）:
  - dedup の verify は誤り 0。
  - dedup の apply で 93 件（複写 18）に展開した。
  - answers_rejudge の apply 後は、measure が answers 44・answers_A 4・answers_rejudge 55 で保留 0、measure_E が answers_rejudge 38 で保留 0。
  - 同じ回答を再び適用すると「保留でない項目への回答」として拒否した（終了コード 1）。
  - 合成で作ったファイルは削除し、実状態で status を出し直した。
- 無効化の確認: 適用後に items.json の I028 の抜粋を 1 文字変えると、その回答は無効（保留）に戻った。対応する問いが無いため、停止して終了コード 1 を返した（items.json は元に戻した）。
- Python テスト全体（Windows、`PYTHONUTF8=1 uv run --with pyyaml pytest tests/ -p no:cacheprovider`、短い `--basetemp`）: 新テストを除いた実行（変更前と同等。新スクリプトは他から参照されない）が 1011 passed / 0 failed / 32 skipped、変更後が 1018 passed / 0 failed / 32 skipped。増えた 7 件は新テストで、すべて合格した。テスト実行による追跡ファイルの変更は無かった。

## 6. 限界・未検証

- 人による実際の判定は未実施。保留 93 件はそのまま残っている。
- 陽性対照（answers_pos、6 件）は items.json の項目ではないため照合していない。元にした抜粋は 318a6d4 時点（改行修正前）のもの。挿入した矛盾の検出確認（6/6 real）に使っており、集計（results.json）には入っていない。作り直すかは未判断。
- 旧 `results.json` と、それを引用している文書（`docs/viewer/judge_record_v1.md` の「0/35」など）は更新していない。現行値との違いは §3 のとおり。
- measure_E の旧 `results.json` は回答の一覧という別形式。`results_current.json` は measure と同じ集計形式に揃えた。

NEXT: 判定シートの 75 問を人が判定し、§4 の 2〜3 を実行する。担当と時期は Yuji の判断。あわせて、judge_record_v1.md の数値に注記を入れるかを判断する。
