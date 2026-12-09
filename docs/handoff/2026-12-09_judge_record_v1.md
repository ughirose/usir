# 旧判定数値への注記と陽性対照の作り直し v1（2026-12-09）

## 結論
- `docs/viewer/judge_record_v1.md` に §6「現行の抜粋との対応」を追加した。旧数値を引く他の 6 文書には 1 行の注記を入れた。元の本文は変更していない。
- 陽性対照の作り直しが必要かを実測し、6 件中 3 件で必要と判断した。
  - `build_positive_controls.py` は変更せずに再実行した。
  - P00〜P02 は判定時と同一の入力になり、旧判定 real 3/3 をそのまま使える。
  - P03〜P05 は抜粋の位置が変わったので作り直した。人の判定待ちとし、盲検シート（3 問）を用意した。
- 判定はしていない（AI にもさせていない）。較正値・閾値・判定ロジック・`aggregate.py`・既存の answers/・answers_pos/・results.json は変更していない。
- main へ fast-forward で取り込んだ（force なし）。作業ブランチは `chore/judge-record-notes`、ワークツリーは `C:\dev\usir-judge-record`（残してある）。

## 1. 陽性対照の作り直しが要るかの実測
方法:
- 現行の items.json を入力に、`build_positive_controls.py`（変更なし）を再実行した。
- 判定時の batch（`measure/batches_pos` の 318a6d4 版）と、判定者が見る入力（指摘文＋抜粋、CRLF→LF、判定入力の SHA-256）を比べた。

| 対照 | 元項目 | 作り直した結果 | 旧判定 | 現行での扱い |
| --- | --- | --- | --- | --- |
| P00 | I003 | 同一 | real | 有効 |
| P01 | I010 | 同一 | real | 有効 |
| P02 | I020 | 同一 | real | 有効 |
| P03 | I028 | 抜粋が別の箇所（文字数は同じ、内容が違う） | real | 判定待ち（シート X01） |
| P04 | I029 | 同上 | real | 判定待ち（X02） |
| P05 | I030 | 同上 | real | 判定待ち（X03） |

- 作り直しで元項目に選ばれるのは、判定時と同じ 6 件（`pos_key.json` は変化なし）。
- `batch_P0.json` の差分は、P03〜P05 の text 6 行だけ。
- P03〜P05 の元は 3 件とも『二百十日』（000148_000751）。旧抜粋と現行の抜粋は文字数が同じで本文が違う。旧抜粋は改行修正前の位置ずれで、別の箇所を切り出していた。
- 判断: 陽性対照は「挿入した矛盾を判定者が real と言えるか」を見るためのもの。それでも、旧 P03〜P05 は現行の指摘場面に基づいていない。作り直した P03〜P05 はまだ誰も判定していないため、「現行の対照で 6/6」とは言えない。そこで P03〜P05 を作り直して判定待ちにした。

### 実装
- 新規 `scripts/viewer/pos_controls_rejudge.py`
  - `status`
    - 照合の規則は `answers_rejudge.py` と同じで、`resolve`、`judge_input_sha`、git 上の判定時の batch の読み方を再利用している。
    - 優先順は answers_pos_rejudge/（人の再判定）、answers_pos/ の順。
    - 出力:
      - `answers_rejudge/pos_status_20261209.{json,md}`
      - 判定待ちがある場合は `extra_sheet_20261209.md` と `extra_answers_template_20261209.json`
  - `apply --answers <file>`
    - 次の場合は拒否する: 欠け、重複、未知の番号、verdict・confidence の不正、状態ファイルが古い、再適用。
    - 書き出し先は `measure/answers_pos_rejudge/rejudge_<date>.json`。判定入力の SHA を回答に記録する。
- 盲検の配慮:
  - シートの表題は「追加判定シート」とした。番号は X01〜X03 で、P との対応は `pos_status_20261209.json` にだけある。
  - 規則名、挿入文であること、旧判定は載せていない。
- 盲検の限界:
  - X01〜X03 の抜粋は、75 問の判定シートにある I028〜I030 の抜粋に 1 文を足したもの。両方を同じ人が判定すると、差分の 1 文に気づく可能性がある。
  - 判定者が `pos_status` を開くと対応が分かる。
  - 75 問のシートに混ぜるか、別の人に判定してもらうかは決めていない。

## 2. 旧数値への注記
`judge_record_v1.md` の変更点:
- 冒頭に注記を入れた。
- §1・§2 の該当行の末尾に〔注記 §6〕を付けた。
- §6 を新設した。§6 の要点は次のとおり。

### Sonnet 判定（既存 9 作品は measure、『弟子』は measure_E）
| 層 | 旧値 | 現行の抜粋で裏づけ | 判定待ち |
| --- | --- | --- | ---: |
| S1 既存 9 作品 | 0/35 | 0/26 | 9 |
| S2 既存 9 作品 | 0/24 | 0/16 | 8 |
| S3 既存 9 作品 | 0/30（lenient 1/30） | 0/0 | 30 |
| C 既存 9 作品 | 0/14 | 0/6 | 8 |
| S1『弟子』 | 0/20 | 0/0 | 20 |
| S2『弟子』 | 0/10 | 0/0 | 10 |
| C『弟子』 | 1/8 | 0/0 | 8 |
| 陽性対照 | 6/6 | 3/3 | 3 |

- 0/26 の 95% 上側信頼限界は 3/26 ≒ 11.5%（旧 0/35 では 8.6%）。

### Gemini 判定と Yuji の一括判断（人間用シート 24 項目）
方法: `build_human_sheet.py` を変更せずに現行データで作り直した。出力先は一時フォルダで、key.json は同一だった。作り直したシートと、判定時のシート（bab30b5 版、HEAD とも項目部分は同一）を項目ごとに比べた。
- 同じ表示になるのは 10 項目（S1 8、C 2）。
  - 対象は H04、H07〜H11、H17、H20、H22、H24。
  - この 10 項目は、Sonnet 判定も現行の抜粋で裏づけがある。
- 表示が違うのは 14 項目。
  - 12 項目は判定待ち。
  - H01・H18（I012、I011）は、シート上の指摘文が旧い言い回しだった。現行と同じ入力での Sonnet 判定は answers_A にある。
- 「24 件すべて not_real」と Yuji の一括承認のうち、現行の表示と同じ入力に対するものは 10 項目。

### 1 行の注記を入れた文書
- `docs/viewer/diagnosis_fix_design_v1.md`
- `docs/handoff/2026-11-27_roadmap_v2_step1_step2_report.md`
- `docs/handoff/2026-11-27_quota_burn_pack_report.md`
- `docs/handoff/2026-11-27_fix_loop_pack_report.md`
- `docs/handoff/2026-11-28_pack3_report.md`、`pack4_report.md`、`pack6_report.md`

注記しなかった文書: 「0/35」などを含んでいても、別の測定の数値である文書。例として `2026-11-27_phase15_stage2_step8_report.md` の「バイト一致場面数 0/35」は場面照合の数値で、判定ではない。

## 3. 検証
- 新テスト `python/tests/test_viewer_pos_controls_rejudge.py` は 10 件。
  - 中立番号の付与、回答の検証（拒否 6 通り）を確かめる。
  - コミット済みの batch が、変更していない生成規則を現行 items.json に当てた結果と一致することを確かめる。
  - 実データで P00〜P02 が有効、P03〜P05 が判定待ちになることを確かめる。
- テストの効き目: 旧い batch に戻すと、実データの 2 件が失敗する。
- Python テスト全体（`PYTHONUTF8=1 uv run --with pyyaml pytest tests/`）:
  - 新テストを除くと 1051 passed、32 skipped。
  - 新テストを含めると 1061 passed、32 skipped。
  - 失敗はどちらも 0 件。
- 合成回答での通し確認（合成データはコミットせず削除した）:
  - 欠けのある回答は拒否された（exit 1）。
  - 正しい回答で、判定待ちが 0 件になった。
  - 再適用は拒否された。
  - 適用後に P03 の抜粋を 1 文字変えると、P03 だけ判定待ちに戻った。
- `git diff` で、変更が新規ファイル、`batch_P0.json`（P03〜P05）、生成物、文書の注記だけであることを確かめた。

## 4. 限界・未対応
- P03〜P05（X01〜X03）と 75 問の人手判定は、まだ行われていない。
- 陽性対照で見ているのは判定者の感度で、診断の検出力ではない（judge_record §5 と同じ）。旧 P00〜P02 の判定者は Sonnet。今後の P03〜P05 を人が判定すると、判定者が混在する。
- Gemini の判定は会話上にしかなく、項目別の回答ファイルが無い。そのため、照合で言えるのは「表示が同じ項目数」まで。
- `measure_H/human_judge_sheet.md` 自体は作り直していない。旧いままで、判定の記録として残している。

## NEXT
1. Yuji が、X01〜X03 の判定者と、75 問のシートとの混ぜ方を決める。
2. 判定後に `python scripts/viewer/pos_controls_rejudge.py apply --answers <記入済み>` を実行する。
3. 75 問は `rejudge_dedup.py apply` → `answers_rejudge.py apply --expanded ...` の順に実行する。
4. 判定が入ったら、judge_record §6 の数値を `status` の出力で更新する。
