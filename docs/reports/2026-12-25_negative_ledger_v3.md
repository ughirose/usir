# 負の知識台帳 v3：同構造欠陥の修正 (2026-12-25)

Plane: `DEV-120`（v2 は `DEV-107`、出どころは `DEV-117` の残件） / ブランチ: `feat/negative-ledger-v3`（起点 `origin/main` `d3fdd0d`） / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル検証のみ）

## 1. 結論
1. `2026-12-25_state_ledger_v2.md` 第5節 7 で「コード上の確認だけ」としていた欠陥を**再現し、修正した**。棄却理由などに U+0085 が入ると、負の知識台帳は以後読めず、追記もできなくなっていた。
2. 同レポートの欠陥 2（記録が無通知で落ちる）と同じ構造も、画面・API の保存処理に見つかり、再現して修正した。
3. 既存の実データ台帳 101 件には影響がない。修正後も `ok=True`、101 件、末尾ハッシュは v2 と同じ `3902f6f2…`。
4. いずれも人工入力での再現で、実運用での発生は確認していない。

## 2. 再現した欠陥と修正

番号は `state_ledger_v2` 第3節に合わせた。

| # | 欠陥 | 修正前 | 修正 |
|---|---|---|---|
| 3 | `append_entry()` は U+0085 を受け付けるが、`load_entries()` の `splitlines()` がそこで行を割る | JSON パースエラーで読み込み・検証・追記が失敗 | `negative_ledger.py`: 行分割を LF だけにした。U+0085 を含む既存の台帳もそのまま読める |
| 2 | `apply_and_save()` が検証・整合性の例外を無視する | 理由 401 字以上、名前 81 字以上、ハッシュ連鎖の破損で、保存は成功と返るが棄却は記録されず、通知もない | `viewer_cli.py`: 理由は 400 字に収めて記録する。それ以外の失敗は `cautions` で通知する。設定の保存は従来どおり成功する |
| 1 | op の形式の不一致（場面注釈） | — | 該当なし。場面注釈は棄却の連携対象ではない |

- 名前・別名は照合に使うため、切り詰めずに失敗を通知する。切り詰めると候補と一致しなくなる。
- 理由の整形には状態遷移台帳の `_clip()` を使った。理由の中の制御文字は空白に置き換わる（以前は検証例外で記録されなかった）。
- 長さの上限と通知が変わるのは `apply_and_save()` だけである。`POST /api/negative` と CLI は、以前から上限超過をエラーで返す。

## 3. テスト

| 対象 | 結果 |
|---|---|
| 新規 `test_negative_ledger_v3.py`（5 件、`data/` 不要）を修正前のコードで実行 | 5 failed（欠陥を検出できることの確認） |
| 台帳系 5 ファイル＋`test_viewer_edit.py`（修正後、`PYTHONUTF8=1`） | 57 passed in 64.57s（exit 0） |
| `negative_ledger.py verify docs/viewer/real_negative_ledger.jsonl` | `ok=True`、101 件、`3902f6f2…` |

新規 5 件の内容: U+0085 を含む記録の往復と再追記、U+0085 を含む行の改ざん検出、長い理由の記録、長い名前の通知、連鎖破損時の通知と台帳の不変。

再現コマンド（`python/` で実行）: `uv run --locked pytest tests/test_negative_ledger_v3.py -q`

**未実行**: `test_viewer_edit.py` 以外の `test_viewer_*.py`、既定の文字コードでの実行、TypeScript のテスト、ブラウザ画面での操作、8080 への反映。

## 4. 限界と残件（今回は変更していない）
1. **画面には棄却理由を送る処理が見当たらない**: `scripts/viewer` を検索した範囲では、`rejectionReason` を送るのは検証用の `state_ledger_v2_eval.py` だけである。欠陥 2 は、現状では API を直接使う場合に起きる。
2. **名前を省いた棄却は ID で登録される**: op に `name` も `label` もないと、`match.term` は `c1` のような ID になり、候補の名前とは一致しないと考えられる。コード上の確認だけで、再現はしていない。
3. **末尾の丸ごと削除は検出できない**: ハッシュ連鎖だけの方式の限界で、状態遷移台帳と同じ。
4. v2 第5節の限界（座標系ズレ、ブラックリスト型の限界、追記の所要時間）はそのまま残る。

## 5. 変更ファイル
- `scripts/viewer/negative_ledger.py`（行分割の修正）
- `scripts/viewer/viewer_cli.py`（理由の切り詰めと失敗の通知）
- `python/tests/test_negative_ledger_v3.py`（新規: 5 テスト）
- `docs/reports/2026-12-25_negative_ledger_v3.md`（本レポート）
- `docs/handoff/HANDOFF.md`（1 項目を追記）
