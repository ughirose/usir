# 残件リスト（継承条件緩和後・20261206）

- 生成: `scripts/viewer/rejudge_inherit_relaxed.py`（機械的な切り分けのみ。AI は判定していない）
- 緩和条件: 新旧抜粋の差が空白・軽い句読点（、。，．,.）のみなら旧判定を継承。それ以外の差は人の判定対象。
- 旧判定は盲検性のため載せていない（監査用に `result_relaxed_20261206.json` の `old_judgment_audit`）。
- 抜粋本文は準備シートの該当節（`## <項目ID>`）を参照。グループは新抜粋が完全に同じ項目。
- 継承可 0 件 / 要確認 0 件（0 グループ） / 残件 93 件（68 グループ）
- 既存の `residual_20261205.md` は変更していない。

# A. 残件（空白・軽い句読点以外の差、または他の条件が不変でない）

## G01（measure / 場面 6 / 2 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I028 | S1 | move_destination_mismatch | 6 | excerpt_text_differs | - |
| I029 | S1 | move_destination_mismatch | 6 | excerpt_text_differs | - |

- I028 指摘: 場面5で圭さんは『温泉』へ向かった／移ったと機械は読んだ。しかし場面6では圭さんは『湯槽のなか』にいる。場所のつながりが食い違っている可能性がある。
- I029 指摘: 場面5で碌さんは『温泉』へ向かった／移ったと機械は読んだ。しかし場面6では碌さんは『湯槽のなか』にいる。場所のつながりが食い違っている可能性がある。

## G02（measure / 場面 18 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I030 | S1 | move_destination_mismatch | 18 | excerpt_text_differs | - |

- I030 指摘: 場面15で下女は『台所』へ向かった／移ったと機械は読んだ。しかし場面18では下女は『椽側』にいる。場所のつながりが食い違っている可能性がある。

## G03（measure / 場面 23 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I031 | S1 | move_destination_mismatch | 23 | excerpt_text_differs | - |

- I031 指摘: 場面22で碌さんは『圭さんのいる原』へ向かった／移ったと機械は読んだ。しかし場面23では碌さんは『青い草の海』にいる。場所のつながりが食い違っている可能性がある。

## G04（measure / 場面 25 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I032 | S1 | move_destination_mismatch | 25 | excerpt_text_differs | - |

- I032 指摘: 場面24で圭さんは『碌さんのもと』へ向かった／移ったと機械は読んだ。しかし場面25では圭さんは『雨と風のなか』にいる。場所のつながりが食い違っている可能性がある。

## G05（measure / 場面 30 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I033 | S1 | move_destination_mismatch | 30 | excerpt_text_differs | - |

- I033 指摘: 場面29で圭さんは『草山の方』へ向かった／移ったと機械は読んだ。しかし場面30では圭さんは『谷』にいる。場所のつながりが食い違っている可能性がある。

## G06（measure / 場面 38 / 3 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I034 | S1 | place_conflict | 38 | excerpt_text_differs | - |
| I035 | S1 | place_conflict | 38 | excerpt_text_differs | - |
| I036 | S1 | place_conflict | 38 | excerpt_text_differs | - |

- I034 指摘: 場面37で圭さんは『台所の方』にいたが、同じ時刻と読める場面38では『宿』にいる。場所が食い違っている可能性がある。
- I035 指摘: 場面37で碌さんは『台所の方』にいたが、同じ時刻と読める場面38では『宿』にいる。場所が食い違っている可能性がある。
- I036 指摘: 場面37で宿の先生は『台所の方』にいたが、同じ時刻と読める場面38では『宿』にいる。場所が食い違っている可能性がある。

## G07（measure / 場面 4 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I037 | S2 | awase_detachment | 4 | excerpt_text_differs | - |

- I037 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は中立・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G08（measure / 場面 5 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I038 | S2 | awase_detachment | 5 | excerpt_text_differs | - |

- I038 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は中立・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G09（measure / 場面 12 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I039 | S2 | awase_irony | 12 | excerpt_text_differs | - |

- I039 指摘: この場面は、出来事の感情は否定的・平常と読めるが、語り口の温度は肯定的・平常と読める。出来事と語り口の調子が逆向きであるため、読み手に温度差の違和感を与える可能性がある。

## G10（measure / 場面 21 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I040 | S2 | awase_detachment | 21 | excerpt_text_differs | - |

- I040 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は否定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G11（measure / 場面 26 / 2 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I041 | S2 | awase_irony | 26 | excerpt_text_differs | - |
| I042 | S2 | awase_detachment | 26 | excerpt_text_differs | - |

- I041 指摘: この場面は、出来事の感情は肯定的・高揚と読めるが、語り口の温度は否定的・平常と読める。出来事と語り口の調子が逆向きであるため、読み手に温度差の違和感を与える可能性がある。
- I042 指摘: この場面は、出来事の感情は肯定的・高揚と読めるが、語り口の温度は否定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G12（measure / 場面 30 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I043 | S2 | awase_irony | 30 | excerpt_text_differs | - |

- I043 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は肯定的・高揚と読める。出来事と語り口の調子が逆向きであるため、読み手に温度差の違和感を与える可能性がある。

## G13（measure / 場面 34 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I044 | S2 | awase_detachment | 34 | excerpt_text_differs | - |

- I044 指摘: この場面は、出来事の感情は肯定的・非常に高揚と読めるが、語り口の温度は肯定的・高揚と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G14（measure / 場面 1 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I059 | S3 | presence_unconfirmed | 1 | excerpt_text_differs | - |

- I059 指摘: 場面1で『tonari_b』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G15（measure / 場面 14 / 6 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I060 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |
| I064 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |
| I066 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |
| I074 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |
| I081 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |
| I084 | S3 | presence_unconfirmed | 14 | excerpt_text_differs | - |

- I060 指摘: 場面14で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I064 指摘: 場面14で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I066 指摘: 場面14で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I074 指摘: 場面14で『下女』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I081 指摘: 場面14で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I084 指摘: 場面14で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G16（measure / 場面 25 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I061 | S3 | presence_unconfirmed | 25 | excerpt_text_differs | - |

- I061 指摘: 場面25で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G17（measure / 場面 11 / 2 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I062 | S3 | presence_unconfirmed | 11 | excerpt_text_differs | - |
| I063 | S3 | presence_unconfirmed | 11 | excerpt_text_differs | - |

- I062 指摘: 場面11で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I063 指摘: 場面11で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G18（measure / 場面 33 / 7 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I065 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I072 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I078 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I082 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I086 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I087 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |
| I088 | S3 | presence_unconfirmed | 33 | excerpt_text_differs | - |

- I065 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I072 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I078 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I082 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I086 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I087 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I088 指摘: 場面33で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G19（measure / 場面 37 / 5 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I067 | S3 | presence_unconfirmed | 37 | excerpt_text_differs | - |
| I068 | S3 | presence_unconfirmed | 37 | excerpt_text_differs | - |
| I070 | S3 | presence_unconfirmed | 37 | excerpt_text_differs | - |
| I076 | S3 | presence_unconfirmed | 37 | excerpt_text_differs | - |
| I077 | S3 | presence_unconfirmed | 37 | excerpt_text_differs | - |

- I067 指摘: 場面37で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I068 指摘: 場面37で『宿の先生』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I070 指摘: 場面37で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I076 指摘: 場面37で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I077 指摘: 場面37で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G20（measure / 場面 8 / 2 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I069 | S3 | presence_unconfirmed | 8 | excerpt_text_differs | - |
| I079 | S3 | presence_unconfirmed | 8 | excerpt_text_differs | - |

- I069 指摘: 場面8で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I079 指摘: 場面8で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G21（measure / 場面 2 / 3 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I071 | S3 | presence_unconfirmed | 2 | excerpt_text_differs | - |
| I073 | S3 | presence_unconfirmed | 2 | excerpt_text_differs | - |
| I085 | S3 | presence_unconfirmed | 2 | excerpt_text_differs | - |

- I071 指摘: 場面2で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I073 指摘: 場面2で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I085 指摘: 場面2で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G22（measure / 場面 0 / 2 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I075 | S3 | presence_unconfirmed | 0 | excerpt_text_differs | - |
| I080 | S3 | presence_unconfirmed | 0 | excerpt_text_differs | - |

- I075 指摘: 場面0で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。
- I080 指摘: 場面0で『碌さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G23（measure / 場面 32 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I083 | S3 | presence_unconfirmed | 32 | excerpt_text_differs | - |

- I083 指摘: 場面32で『圭さん』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。

## G24（measure / 場面 22 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I092 | C | control | 22 | excerpt_text_differs | - |

- I092 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G25（measure / 場面 27 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I093 | C | control | 27 | excerpt_text_differs | - |

- I093 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G26（measure / 場面 29 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I094 | C | control | 29 | excerpt_text_differs | - |

- I094 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G27（measure / 場面 35 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I096 | C | control | 35 | excerpt_text_differs | - |

- I096 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G28（measure / 場面 36 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I097 | C | control | 36 | excerpt_text_differs | - |

- I097 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G29（measure / 場面 28 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I098 | C | control | 28 | excerpt_text_differs | - |

- I098 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G30（measure / 場面 13 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I099 | C | control | 13 | excerpt_text_differs | - |

- I099 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G31（measure / 場面 24 / 1 件）

準備シート: `scripts/viewer/measure/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I100 | C | control | 24 | excerpt_text_differs | - |

- I100 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G32（measure_E / 場面 9 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I000 | S1 | pov_contamination | 9 | excerpt_text_differs | - |

- I000 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G33（measure_E / 場面 9 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I001 | S1 | pov_contamination | 9 | excerpt_text_differs | - |

- I001 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G34（measure_E / 場面 9 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I002 | S1 | pov_contamination | 9 | excerpt_text_differs | - |

- I002 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G35（measure_E / 場面 9 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I003 | S1 | pov_contamination | 9 | excerpt_text_differs | - |

- I003 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G36（measure_E / 場面 9 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I004 | S1 | pov_contamination | 9 | excerpt_text_differs | - |

- I004 指摘: この語りの視点人物は『子路』だが、【】の箇所は『子貢』の内面や知覚として読める。視点が混ざっている可能性がある。

## G37（measure_E / 場面 17 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I005 | S1 | pov_contamination | 17 | excerpt_text_differs | - |

- I005 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G38（measure_E / 場面 17 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I006 | S1 | pov_contamination | 17 | excerpt_text_differs | - |

- I006 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G39（measure_E / 場面 17 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I007 | S1 | pov_contamination | 17 | excerpt_text_differs | - |

- I007 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G40（measure_E / 場面 23 / 2 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I008 | S1 | move_destination_mismatch | 23 | excerpt_text_differs | - |
| I009 | S1 | move_destination_mismatch | 23 | excerpt_text_differs | - |

- I008 指摘: 場面21で孔子は『衛を去る』へ向かった／移ったと機械は読んだ。しかし場面23では孔子は『陳蔡の厄』にいる。場所のつながりが食い違っている可能性がある。
- I009 指摘: 場面21で子路は『孔子の側』へ向かった／移ったと機械は読んだ。しかし場面23では子路は『陳蔡の厄』にいる。場所のつながりが食い違っている可能性がある。

## G41（measure_E / 場面 25 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I010 | S1 | move_destination_mismatch | 25 | excerpt_text_differs | - |

- I010 指摘: 場面24で子路は『老人の家』へ向かった／移ったと機械は読んだ。しかし場面25では子路は『家中』にいる。場所のつながりが食い違っている可能性がある。

## G42（measure_E / 場面 28 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I011 | S1 | pov_contamination | 28 | excerpt_text_differs | - |

- I011 指摘: この語りの視点人物は『子路』だが、【】の箇所は『霊公』の内面や知覚として読める。視点が混ざっている可能性がある。

## G43（measure_E / 場面 28 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I012 | S1 | pov_contamination | 28 | excerpt_text_differs | - |

- I012 指摘: この語りの視点人物は『子路』だが、【】の箇所は『霊公』の内面や知覚として読める。視点が混ざっている可能性がある。

## G44（measure_E / 場面 28 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I013 | S1 | pov_contamination | 28 | excerpt_text_differs | - |

- I013 指摘: この語りの視点人物は『子路』だが、【】の箇所は『霊公』の内面や知覚として読める。視点が混ざっている可能性がある。

## G45（measure_E / 場面 30 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I014 | S1 | pov_contamination | 30 | excerpt_text_differs | - |

- I014 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G46（measure_E / 場面 30 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I015 | S1 | pov_contamination | 30 | excerpt_text_differs | - |

- I015 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G47（measure_E / 場面 38 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I016 | S1 | pov_contamination | 38 | excerpt_text_differs | - |

- I016 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G48（measure_E / 場面 38 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I017 | S1 | pov_contamination | 38 | excerpt_text_differs | - |

- I017 指摘: この語りの視点人物は『子路』だが、【】の箇所は『孔子』の内面や知覚として読める。視点が混ざっている可能性がある。

## G49（measure_E / 場面 2 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I018 | S1 | awase_detachment | 2 | excerpt_text_differs | - |

- I018 指摘: この場面は、出来事の感情は強く肯定的・高揚と読めるが、語り口の温度は肯定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G50（measure_E / 場面 38 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I019 | S1 | awase_detachment | 38 | excerpt_text_differs | - |

- I019 指摘: この場面は、出来事の感情は強く否定的・非常に高揚と読めるが、語り口の温度は否定的・高揚と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G51（measure_E / 場面 5 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I020 | S2 | awase_detachment | 5 | excerpt_text_differs | - |

- I020 指摘: この場面は、出来事の感情は否定的・非常に高揚と読めるが、語り口の温度は中立・高揚と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G52（measure_E / 場面 12 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I021 | S2 | awase_detachment | 12 | excerpt_text_differs | - |

- I021 指摘: この場面は、出来事の感情は肯定的・高揚と読めるが、語り口の温度は中立・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G53（measure_E / 場面 14 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I022 | S2 | awase_detachment | 14 | excerpt_text_differs | - |

- I022 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は中立・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G54（measure_E / 場面 18 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I023 | S2 | awase_irony | 18 | excerpt_text_differs | - |

- I023 指摘: この場面は、出来事の感情は否定的・平常と読めるが、語り口の温度は肯定的・高揚と読める。出来事と語り口の調子が逆向きであるため、読み手に温度差の違和感を与える可能性がある。

## G55（measure_E / 場面 21 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I024 | S2 | awase_detachment | 21 | excerpt_text_differs | - |

- I024 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は中立・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G56（measure_E / 場面 29 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I025 | S2 | awase_detachment | 29 | excerpt_text_differs | - |

- I025 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は否定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G57（measure_E / 場面 32 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I026 | S2 | awase_detachment | 32 | excerpt_text_differs | - |

- I026 指摘: この場面は、出来事の感情は肯定的・高揚と読めるが、語り口の温度は肯定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G58（measure_E / 場面 33 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I027 | S2 | awase_detachment | 33 | excerpt_text_differs | - |

- I027 指摘: この場面は、出来事の感情は肯定的・平常と読めるが、語り口の温度は肯定的・静かと読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G59（measure_E / 場面 36 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I028 | S2 | awase_detachment | 36 | excerpt_text_differs | - |

- I028 指摘: この場面は、出来事の感情は否定的・高揚と読めるが、語り口の温度は否定的・平常と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G60（measure_E / 場面 37 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I029 | S2 | awase_detachment | 37 | excerpt_text_differs | - |

- I029 指摘: この場面は、出来事の感情は否定的・非常に高揚と読めるが、語り口の温度は否定的・高揚と読める。出来事に比べて語りが距離を置いて冷静すぎるため、読み手に温度差の違和感を与える可能性がある。

## G61（measure_E / 場面 1 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I030 | C | control | 1 | excerpt_text_differs | - |

- I030 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G62（measure_E / 場面 31 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I031 | C | control | 31 | excerpt_text_differs | - |

- I031 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G63（measure_E / 場面 11 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I032 | C | control | 11 | excerpt_text_differs | - |

- I032 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G64（measure_E / 場面 13 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I033 | C | control | 13 | excerpt_text_differs | - |

- I033 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G65（measure_E / 場面 6 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I034 | C | control | 6 | excerpt_text_differs | - |

- I034 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G66（measure_E / 場面 7 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I035 | C | control | 7 | excerpt_text_differs | - |

- I035 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G67（measure_E / 場面 26 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I036 | C | control | 26 | excerpt_text_differs | - |

- I036 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

## G68（measure_E / 場面 8 / 1 件）

準備シート: `scripts/viewer/measure_E/rejudge_prep_20261203.md`

| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |
| --- | --- | --- | --- | --- | --- |
| I037 | C | control | 8 | excerpt_text_differs | - |

- I037 指摘: この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。

# B. 要確認（判定に影響しうる差があり、継承可に含めない）

