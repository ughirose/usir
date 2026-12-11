# 段D手順の試行 v1（2026-12-11、記入者: Claude Code）

**注意: ここで使った確定注釈は AI（Claude）の暫定であり、人手の正解データではない。数値は性能値ではない。較正・閾値の調整・版の優劣判断に使わない。**

## 結論
- 公開テキスト1作品で、取り込み → 台帳への注釈の書き込み → `measure_annotations.py` による適合率・再現率の算出まで、エラーなく動いた（終了コードは v19・v15 とも 0）。
- 出力の正解側の件数は書き込んだ注釈と一致した（人物10、登場21、移動18、確定場面 6/6）。
- 段Dの完了条件（解消3件、作者の確定注釈3作品、算出）は未達のまま。この試行は数に入れない。

## 1. 対象と条件
- 作品: 芥川龍之介「妙な話」と本文から同定（ファイルに題名は無い）。作品ID `000879_000103`、6場面。
- 本文: `C:\dev\usir-viewer-recall\data\aozora_eval19\000879_000103.txt`（ダウンロードなし）。取り込み後の `text.txt` の SHA-256 は `a5849b3de65c28cd806160397a67046c9b38079d28635a46c9a23c4257891af6`。
- 内蔵9作品ではないが、v19 の評価に使った200作品に含まれる。独立な標本ではない。
- コード: `origin/main` 5d07d97。nishiki は `C:\dev\nishiki-mainint\target\release\nishiki.exe`（ビルド元 commit は未確認）。
- データ置き場はセッションの一時フォルダ。`C:\dev\usir-works`（人手の正解用）には何も書いていない。

## 2. AI暫定注釈の作り方
- 候補（`suggest`、編集タブ）を出力する前に、場面ごとの本文だけを読んで決めた。
- 台帳へは `ledger_edit.apply_ops` と `save_ledger_doc`（編集タブの保存と同じ検証）で書いた。エラー0、警告0。
- 登場: その場面の出来事で行動する、または居合わせる人物（作中で語られる話の中も含む）。言及だけの人物は除く。
- 移動: 人物が実際に移動し、場所が本文に書かれているもの。意図だけ・否定の移動は除く。
- 判断が分かれうる点: 乗り物（電車）や「家」を場所に数えた。語り手は名前を「私」、別名を「語り手」にした。

## 3. 実行コマンド
```
python scripts/viewer/viewer_cli.py import <本文> --data-root <一時フォルダ> --work 000879_000103 --nishiki <nishiki.exe>
python annotate.py   # 付録の注釈を apply_ops で書き込む
python scripts/viewer/measure_annotations.py 000879_000103 --data-root <一時フォルダ> --out measure_v19.json
git show 73b58dd:scripts/viewer/annotation_suggest.py > annotation_suggest_v15.py
python scripts/viewer/measure_annotations.py 000879_000103 --data-root <一時フォルダ> --module annotation_suggest_v15.py --out measure_v15.json
```

## 4. 出力（AI暫定の注釈に対する値。性能値ではない）
```
版: annotation_suggest.v19　確定場面のある作品: 1 / 1
## 000879_000103（確定場面: 登場 6、移動 6 / 全 6）
  人物一覧: 適合率 1.000 (1/1)  再現率 0.100 (1/10)
  登場: 適合率 0.724 (21/29)  再現率 1.000 (21/21)
  移動: 適合率 0.600 (9/15)  再現率 0.500 (9/18)
  移動の主語の一致（一致した移動のうち正解に主語があるもの）: 0.444 (4/9)

版: annotation_suggest.v15　確定場面のある作品: 1 / 1
## 000879_000103（確定場面: 登場 6、移動 6 / 全 6）
  人物一覧: 適合率 1.000 (1/1)  再現率 0.100 (1/10)
  登場: 適合率 0.724 (21/29)  再現率 1.000 (21/21)
  移動: 適合率 0.600 (9/15)  再現率 0.500 (9/18)
  移動の主語の一致（一致した移動のうち正解に主語があるもの）: 0.444 (4/9)
```
- この1作品では v15 と v19 の件数が同じだった。版の差の有無はここからは言えない。
- 人物一覧の 1/1 は、候補が「語り手」1件だけで、注釈側でその語り手に別名「語り手」を付けたことによる。この別名が無ければ 0/1 になる。

## 5. 限界・未検証
- 注釈者は AI 1者。調査中に `annotation_suggest.suggest()` の構造と v19 の取込報告を読んでいる（抽出パターン本体と、この作品の候補は注釈前に見ていない）。
- 1作品・6場面。
- 場所は包含一致なので、部分的な一致も的中になる。
- 閲覧画面の編集タブは通していない。画面から人が確定する操作は未検証のまま。
- 手順書の `usir-main` ワークツリーは作らず、`C:\dev\usir-stage-d` で実行した。
- コードは変えていない。全体の harness は実行せず、`python -m pytest python/tests/test_viewer_measure_annotations.py` のみ実行した（4件通過）。

## 付録: AI暫定注釈（本文は含まない）
```yaml
# AI暫定注釈（Claude 作成、2026-12-11）。人手の正解データではない。較正に使わない。
characters:
  - id: c_watashi
    name: 私
    status: confirmed
    aliases:
      - 語り手
    pronouns:
      - 私

  - id: c_murakami
    name: 村上
    status: confirmed
    pronouns:
      - 僕

  - id: c_chieko
    name: 千枝子
    status: confirmed
    aliases:
      - 妹
    pronouns:
      - あいつ

  - id: c_otto
    name: 千枝子の夫
    status: confirmed
    aliases:
      - 夫
      - 旦那様

  - id: c_tsuma
    name: 僕の妻
    status: confirmed
    aliases:
      - 妻
      - 姉さん

  - id: c_akabo
    name: 赤帽
    status: confirmed

  - id: c_douryou
    name: 夫の同僚
    status: confirmed
    aliases:
      - 同僚

  - id: c_shikan
    name: 海軍将校の夫妻
    status: confirmed

  - id: c_kazaguruma
    name: 風車売り
    status: confirmed
    aliases:
      - 風車売

  - id: c_yujin
    name: 村上の友人たち
    status: confirmed
    aliases:
      - 友人
entries: []
sceneAnnotations:
  - scene: 1
    present:
      - c_watashi
      - c_murakami
    moves:
      - subject: c_murakami
        kind: to
        place: 珈琲店

  - scene: 2
    present:
      - c_murakami
      - c_chieko
      - c_tsuma
    moves:
      - subject: c_chieko
        kind: to
        place: 電車
      - subject: c_chieko
        kind: from
        place: 中央停車場
      - subject: c_chieko
        kind: to
        place: 停留場

  - scene: 3
    present:
      - c_chieko
      - c_akabo
    moves:
      - subject: c_chieko
        kind: to
        place: 中央停車場
      - subject: c_chieko
        kind: from
        place: 停車場

  - scene: 4
    present:
      - c_chieko
      - c_tsuma
      - c_akabo
      - c_douryou
      - c_shikan
      - c_kazaguruma
    moves:
      - subject: c_chieko
        kind: from
        place: 家
      - subject: c_chieko
        kind: to
        place: 停車場
      - subject: c_chieko
        kind: from
        place: 改札口
      - subject: c_chieko
        kind: to
        place: 車寄せ

  - scene: 5
    present:
      - c_chieko
      - c_otto
      - c_tsuma
      - c_akabo
      - c_douryou
    moves:
      - subject: c_chieko
        kind: to
        place: 佐世保
      - subject: c_chieko
        kind: from
        place: 中央停車場
      - subject: c_otto
        kind: to
        place: マルセイユ
      - subject: c_otto
        kind: to
        place: カッフェ
      - subject: c_akabo
        kind: from
        place: カッフェ
      - subject: c_otto
        kind: to
        place: 日本

  - scene: 6
    present:
      - c_watashi
      - c_murakami
      - c_yujin
    moves:
      - subject: c_yujin
        kind: to
        place: カッフェ
      - subject: c_watashi
        kind: from
        place: カッフェ
```
