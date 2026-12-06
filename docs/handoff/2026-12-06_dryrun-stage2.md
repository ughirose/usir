# Dry-Run 段階2（形を変えた実装）(2026-12-06, 記入者: Claude Code)

依頼: Drive `Claude-Sync/inbox/2026-12-06_dryrun_stage2_impl_pack_v1.md`。仕様: 同 `2026-12-06_dryrun_stage2_redesign_v1.md` §3.1。
ブランチ `feat/dryrun-stage2`（ワークツリー `C:\dev\usir-dryrun2`、origin/main `854932a` から）。

## 決定事項
- 自動書き戻しはしない。`viewer_cli.py serve` のときだけ第5タブ「影響試算」（s5）を差し込む。静的出力（`build_viewer.build(editable=False)` / `viewer_cli.py build`）は変えない。
- `POST /api/dryrun`（`viewer_cli.run_dryrun`）: 毎回台帳を読み直し、`dryrun_impact.simulate_dryrun` と `ledger_structure.analyze_ledger_structure` をそのまま呼ぶ。ファイル書き込みなし。入力の検証: item 必須、fromScene 1..N、toScene 空 or fromScene..N、maxHops 1..5（既定3）。確定でない項目は 400。
- 応答の守備範囲: `coverage`（前提登録済み場面数／未登録場面）、`excludedDeps`（読み込み時の除外記述のうち "dependsOn" を含むもの）、`otherLoadNotes`（それ以外の除外記述）、`metadataMissing`（自分の scenePremises も、自分を指す dependsOn も無い）。キー名に "warning" を使わない（`test_viewer_edit.py` の FORBIDDEN がページ内の "warning" を禁止しているため）。
- s5 画面: 項目プルダウン（確定のみ、[依存N / 前提M]）、開始・終了場面、ホップ上限、「台帳の範囲で試算」。結果の先頭に守備範囲。場面ボタンは既存 `jumpScene(n)`、項目ごとの「編集タブで開く」は編集タブのデータ `ED` から kind/host を引いて `edOpen` を呼ぶだけ（保存しない）。場面順／ホップ・種別順の切替。入力は sessionStorage に残し、編集後の再読み込みでも引き継ぐ（自動実行はしない）。
- Case B（`ledger_edit.py`）: 確定→非確定に変わったときだけ、`_depends_refs` で参照元があれば通知。人物の場合は配下の伏線 id も対象（`load_dryrun_ledger` は非確定人物の伏線も読まないため）。伏線は status 未記載＝確定として扱う（`load_dryrun_ledger` と同じ）。
- Case C（`ledger_edit.py`）: resolvedScene が変わって整数になったとき、同じ項目の stateIntervals（toScene が無い、または resolvedScene より後）と scenePremises（resolvedScene より後の場面を含む）を列挙して通知。台帳は自動で変えない。設定項目の伏線の場合は、Dry-Run メタデータが項目直下にあるため項目直下を見る。同じ値の再保存では通知しない（保存のたびに同じ通知が出るのを避けるため）。
- Case A（`dryrun_impact.format_dryrun_text`）: 読み込み時の除外記述が1件以上あるとき「## 台帳読み込み時に除外した記述（K 件）」節を出す。0件なら出力は従来どおり。

## 検証（実測）
- 新規 `python/tests/test_viewer_dryrun.py` 24件。実装前は 20 件失敗・4 件成功（成功は「通知が出ない側」と静的出力不変の確認）、実装後は 24 件成功。
- 全体（`uv run --with pyyaml pytest`、origin/main と HEAD を同じ方法で `git archive` 展開して実行）: 変更前 45 failed / 808 passed / 27 skipped、変更後 45 failed / 832 passed / 27 skipped。失敗したテストの集合は一致。失敗45件の原因は調べていない（展開先に .git・node_modules が無いことが関係するものがある可能性。推測）。うち `test_dryrun_impact` 2件・`test_ledger_structure` 2件・`test_dryrun_adopt` 1件は cp932 の標準出力の問題で、`PYTHONIOENCODING=utf-8` なら変更前後とも成功。
- `python/pyproject.toml` に pyyaml が無いため `--with pyyaml` が必要（既知、未対応）。
- 実機（組み込みブラウザ、サンプル台帳をスクラッチへ複写して serve）: loc-aso 場面8〜 → 守備範囲 29/40（未登録11）、該当31場面、波及6件。場面ボタンで s1 へ遷移。依存項目の「編集タブで開く」で正しいフォーム（伏線・host 付き）が開く。編集タブで loc-aso を candidate に保存 → 画面に Case B の通知、s5 のプルダウンから loc-aso が消え、item-watch 場面20〜 の再試算で守備範囲 16/40・除外 dependsOn 6件。confirmed に戻すと 29/40・0件に戻る。リポジトリ内のサンプル台帳は変更していない。

## 未完了
- `dependsOn` / `stateIntervals` / `scenePremises` の編集UI、`dryrun_adopt.py` の画面統合、`--scenes-dir` 対応（いずれも範囲外）。
- 撤退・凍結基準の実測（『二百十日』以外の30場面以上の公開テキスト1作）は未実施。`scripts/viewer/data/` に該当作品が無い。

## 次の一手
- 30場面以上の公開テキストを1作用意し、台帳＋Dry-Run メタデータの登録時間・`s2` に対する上乗せ場面数・s5 からの確認の実用感を測る。
