# 段D使用記録 U-002・U-007・undo/redo停止（U-030）の対処 v1（2026-12-15、記入者: Claude Code）

置き場所: Google Drive `Claude-Sync/inbox`、usir の `docs/reports/`、worldcraft の `docs/reports/`（同じ内容）。

## 1. 結果
依頼文に番号がなく、質問して「U-002・U-007・U-016 の残り」に決めた。U-016 の残り（undo/redo 後の停止）は新番号 U-030 で起票し、解消した。U-002・U-007 は手間を減らす表示変更を入れたが、**未解消のまま残る**。

| 項目 | 内容 | PR | 使用記録 |
| --- | --- | --- | --- |
| U-030 undo/redo 後の停止 | 全文の構文解析を Worker で実行 | https://github.com/ughirose/worldcraft/pull/968 | 解消 |
| U-007 人物でない語が候補に出る | 「人物でない可能性」の候補を折りたたみに分ける | https://github.com/ughirose/usir/pull/10 | 未解消 |
| U-002 移動の抽出漏れ | 場所らしい語を一覧にして、押すと移動に追加 | 同上 | 未解消 |

マージ: 2件とも GitHub Actions を待たずにローカル検証でマージした。**CI は未確認**（無料枠切れ。PR 作成時点の結果は PR 画面で確認できる）。常用の `C:\dev\usir-main` と 8080 は更新していない。

## 2. U-030（worldcraft plotailor）
- 原因: undo/redo 後の `runAnalysis(true)` → `analyzeImmediate` が、全文の `NarrativeLinterEngine.analyzeDocument` をメインスレッドで実行していた。CPU プロファイル（縦・undo）で `analyzeImmediate` が 約446ms、うち `analyzeDocument` が 約417ms（プロファイラの負荷込み）。
- 変更: 構文解析用の Worker（`plotailor/src/worker/syntaxWorker.ts`）で同じ解析を行う。結果は同期版と同じ（全文解析のまま）。待つ間に本文が変わった結果は捨てて解析し直す。Worker が無い・失敗した環境は従来の同期処理。打鍵の経路は変えていない。Worker へは表記ルール、入力リズムの状態、ジャンル設定を渡す。Kasane は従来どおりメインスレッド。
- 判定基準（測定前に固定）: undo/redo 後の長い処理の中央値 200ms 以下、打鍵の中央値 36ms 以下、装飾の件数が修正前と一致。

測定条件: 『こころ』184,899字・1章、`vite build` + `vite preview`、推敲モデルあり、headless Chromium 1280x800。修正後2回、修正前2回。値は ms。

| 値 | 修正前（2回） | 修正後（2回） |
| --- | --- | --- |
| 縦 undo 後の長い処理の中央値（最大） | 335 / 339（379・390） | 0 / 0（92・107） |
| 横 undo 後の長い処理の中央値（最大） | 233 / 226（249・246） | 0 / 0（58・56） |
| 縦 redo 後の長い処理の中央値（最大） | 226 / 226 | 52 / 53（66・55） |
| 横 redo 後の長い処理の中央値（最大） | 226 / 223 | 0 / 0（0・51） |
| 縦 打鍵の中央値（先頭・中央・末尾） | 31〜36 | 28.3〜32.4 |
| 横 打鍵の中央値（同） | 10〜12 | 10.2〜13.1 |

- 装飾の件数（`.cm-lint-warning`・`.cm-pronoun-missing`・`.cm-lint-multiple`）は修正前後で一致（縦 undo 後 244・1・1262、redo 後 244・1・1264、横 5・0・6）。
- テスト: 追加3件（同期版との一致、古い結果の破棄、Worker なし/失敗時）。plotailor の vitest 全体 1857 passed・2 skipped、typecheck と `vite build` は成功。既存の「連続した undo では同期実行せず…」のテストは、Worker が無いときに呼び出しの中で同期解析する形に直して通した（テストは変更なし）。
- 限界: 縦の redo 後に 約53ms の長い処理が残る（原因は未調査）。undo/redo の操作から描画までは縦 約85〜94ms で、修正前（約88ms）から変わらない。最大値には Worker の初回起動（約670KB）が含まれる可能性がある（推測）。実ブラウザ、実 IME の変換中、別の PC では測っていない。貼り付け（約556ms）と再読み込み（約2.0秒）は対象外。
- 測定の経緯: 修正後の1回目の測定は推敲モデルを置く前に走ったため破棄し、モデルを手元のコピーから置いて測り直した。

## 3. U-007・U-002（usir）
抽出規則・候補・順位・上限6は変えていない（`annotation_suggest.suggest` の出力は変更なし）。`GEO` は語尾の部分を定数 `_GEO_SUFFIX` に切り出しただけで、文字列は変更前と同一。

- U-007: 人物の候補一覧で、`doubtful` の候補を折りたたみ「人物でない可能性（N件）」に分けた。候補は消さない。場面の注記も分けた。記録の例で確認: 000879_043016 のトロッコ（言及37回）、000121_000637 のお星さま（言及2回）はいずれもこの折りたたみに入り、既定の一覧には出ない。**印が付かない人物でない候補は残る**（過去の測定で 人物でない候補165件中120件、72.7%）。
- U-002: 場面の注釈欄に、折りたたみ「抽出されていない場所らしい語」を追加した。会話文の外で、`GEO` の語尾規則（館・川・橋など）に合い、移動候補にない語を最大12語出す（`edit_payload` の `placeWords`）。押すと「へ行く・採用」の行を追加する（人物と向きは利用者が確認）。
  - 確認: 内蔵ブラウザで雑貨屋を押して行が追加されることを確認。
  - 精度: 2作品（上の2作品）で出た語は11語。私の目視（盲検ではない）で、場所と読めるのが9語、場所でないのが車台・時町の2語。正解データがなく、**抽出漏れの回収率は測っていない**。過去の正解158件のファイルはリポジトリに見当たらなかった。
- テスト: 追加5件（`python/tests/test_viewer_stage_d_fixes9.py`）。実装前に4件が失敗し、実装後に成功（1件は moves 不変の確認）。fixes4・fixes8・edit と合わせて36件成功。`python scripts/harness.py test`: 2 failed・1316 passed・32 skipped。失敗は `test_realtime_decoder.py::test_run_experiment_on_all_domains`（Ollama 応答、fixes8 と同じ）と `test_viewer_title_contrast.py::test_cli_title_option`（Windows の cp932 出力の読み取り。変更前の origin/main でも失敗するので今回の変更とは無関係）。TS の Vitest は worktree に node_modules がなくスキップ。
- 取得した作品の本文は scratchpad のみに置き、コミットしていない。

## 4. 残り
- U-002・U-007 は `[ ]` のまま。次に進めるには、規則の変更を未使用作品で事前基準つきに評価する必要がある（v20・v21 は取込基準を満たさなかった）。
- U-013〜015 は PR 937 でマージ済みだが、使用記録の印が `[ ]` のまま（今回の対象外）。
- worldcraft の PR https://github.com/ughirose/worldcraft/pull/967（段D U-002・U-007・U-016 の報告）は未マージのまま。
- `test_cli_title_option` は Windows で失敗する既存の問題。
