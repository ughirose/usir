# 陽性対照の判定の有効性 20261209

- 生成: `scripts/viewer/pos_controls_rejudge.py`（機械的な照合のみ。AI は判定していない）
- 現行の対照: `measure/batches_pos/batch_P0.json`（`build_positive_controls.py` を変更せず、現行 items.json から再生成）。
- 有効: 判定時に見た指摘文＋抜粋が現行の対照と同一（判定入力の SHA-256 一致）。保留: 人の判定が要る（シート上の番号 X..）。
- `answers_pos/` は変更していない（旧判定の記録）。

- 有効 3 件（real 3、unclear 0、not_real 0）、保留 3 件。

| 対照 | 元項目 | 状態 | 採用元 | 判定 | 不一致で外した元 | シート番号 |
| --- | --- | --- | --- | --- | --- | --- |
| P00 | I003 | valid | answers_pos | real | - | - |
| P01 | I010 | valid | answers_pos | real | - | - |
| P02 | I020 | valid | answers_pos | real | - | - |
| P03 | I028 | pending | - | - | answers_pos | X01 |
| P04 | I029 | pending | - | - | answers_pos | X02 |
| P05 | I030 | pending | - | - | answers_pos | X03 |
