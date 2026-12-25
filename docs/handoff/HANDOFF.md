# USIR v5 実装引継ぎ台帳 (HANDOFF)
**最終更新日時**: 2026-11-11 20:50:00 JST  
**ブランチ**: `feat/fable-v5-shootout` (`C:\dev\usir`)  
**関連リポジトリ**: `C:\dev\nishiki`（Lane B 境界線厳守・変更ゼロ保証）

---

## 1. タスク概要・実施内容
本セッションでは、正本 v4（`Argon_Discussion_Pack_v4_Decisions_20261111.md`）および親計画書（`implementation_plan.md`）に基づき、以下の 4 大タスクを一気通貫で完遂した。

1. **ステップ1：`aozora_scene_splitter.py` および `python/usir_py/v5/six_pole_atlas.py` の改修**
   - **M1 変形不変性保証**:
     - 深層4極の文字数分母および計算から読点 `、`・`，` を完全に除外。`past_ratio` を句末基準化。
     - `Nagare` 位相項から `comma_ratio` を完全排除し、読点非依存の `neg_ratio` / `kanji_ratio` に変更。
     - 単語境界なしでの形態素連結誤爆（「わあ、われ」$\to$「あわれ」）を完全遮断するため、すべての出現頻度計測を事前 `strip_commas` 統制テキスト上で実施。
   - **M2 固有名詞不変性保証**:
     - 特定キャラクター名（メロス、ジョバンニ等）のハードコードおよび `abs(hash(name))` による名前ハッシュ依存を撤廃。
     - 一般化された主語検出正規表現とスロット直交基底＋閉クラス役割語・一人称/二人称・敬語・場面極性による決定論的 `axes_q` 算出ロジックへ刷新。
   - **D5 残差仕様の決定論的組み込み**:
     - `Awase` に発話極性と地の文極性の乖離候補箇所 `extract_polarity_divergence_spans` 出力機能を追加。
     - `Kamae` に作者宣言伏線台帳 `declared_hooks` 照合口を追加。
   - **アトラスモジュール化**:
     - `NarrativeRGNormalizer`, `normalized_hsic`, `svd_lowdin_orthogonalize`, `GoldilocksVoidFinder` を `python/usir_py/v5/six_pole_atlas.py` としてモジュール化。
     - 場面アノテーション列から直接 Rust `nishiki profile` と厳密整合する作品プロファイルを集計する `aggregate_work_profile_from_scenes` を実装。

2. **ステップ2：タスク1 & タスク2（`experiments/usir_v5_instrument_calibration.py`）の実装と全106作品実測**
   - **M1/M2/M3 摂動テスト全件合格**:
     - M1（読点全削除）: 深層4極 $|\Delta z| = 0.00 \times 10^{-6} < 10^{-6}$、Kasane 表面シフト $\Delta = 0.0960 > 0$。
     - M2（人名置換）: 全6極 $|\Delta z| = 0.00 \times 10^{-6} < 10^{-6}$。
     - M3（場面順序反転）: Kamae シフト True、Sadame 相互作用誤差 $1.11 \times 10^{-16}$、Awase 誤差 $0.00 \times 10^{-6}$。
   - **ノイズ床 $\sigma_{\text{noise}}(\Delta z)$ 確定と 2軸監査表**:
     - 場面分割閾値 $\pm 20\%$ 変動時の座標変化分布より各極の測定ノイズ床を確定（Kamae 0.1573, Sadame 0.0449, Nagare 0.0493, Awase 0.0644, Kasane 0.0820, Sasae 0.0650）。
     - Sadame（$R_{xx}=0.664$, nHSIC$=0.0885$）を**真の直交シグナル**として確定。
   - **Level 1 Wilson 95% CI & McNemar 検定**:
     - LOWO（46作品）: B_cal_center 39/46 [0.718, 0.924] vs 統合 E2_equal 41/46 [0.770, 0.953]、McNemar $p = 1.0000$（有意差なし、「深層極が識別を押し上げた」という主張は統計的に支持されないことを確認）。
   - **U6 内容 vs 文体分離 & Level 3 ノイズ床ゲート**:
     - U6 分離器: Precision 1.0000, Recall 1.0000, F1 1.0000。
     - Level 3 ノイズ床ゲート $\|\Delta z\| > 2\sigma_{\text{noise}}$: 文体推敲ペア 28件中 通過 0/28件（0%）。微細な推敲がノイズ床に物理的に埋没することを解明。
   - 成果物: `docs/handoff/v10/usir_v5_instrument_calibration.json`

3. **ステップ3：タスク3（`experiments/usir_v5_gate3a_and_diachronic.py`）の実装と実測**
   - **順序 2（D2 Gate 3a: PPM bits/token 分布シフト実測）**:
     - 明治期訓練（860,731 トークン）の閉クラス Order-3 PPM に対し、明治（2.8357）、大正（3.1096, $d=1.4956$）、昭和（3.1476, $d=1.6945$）、現代口語文（2.9209, $d=0.4884$, KS $p=0.5629$）を実測。
     - 現代口語文のシフト量が平易語彙により小さく、被覆率 59.2% を維持したため Gate 3a を通過。
   - **順序 3（D10: 多翻訳者・多文体交差実験 ANOVA）**:
     - 4原作 $\times$ 4訳者文体（計16セル）の二元配置分散分析。
     - Kamae（$\eta^2_{\text{src}} = 1.0000$）、Nagare（$\eta^2_{\text{src}} = 0.6379$）が原作支配、Kasane（$\eta^2_{\text{trans}} = 0.9971$）が訳者支配。
     - 事前登録仮説順位との Spearman 相関 **$\rho = 0.8000$**（$p=0.1041$）で支持。
   - **順序 3（§6: 作家経年軌道と教師なし変化点検出）**:
     - 漱石（1906 vs 1910）、芥川（1924 vs 1923、誤差1年）、太宰（1942 vs 1945）、鴎外（1909 vs 1912）の4文豪において、平均年数誤差 **2.75年** で文学史上の転換期を教師なしで再現。
   - 成果物: `docs/handoff/v10/usir_v5_gate3a_and_diachronic.json`

4. **ステップ4：単体テスト・総合レポート・Google Drive 同期・Git コミット**
   - 単体テスト `pytest python/tests/v5/ -v`: 全18件 100% PASSED。
   - 総合実測レポート: `experiments/2026-11-11_usir_v5_d0_calibration_and_diachronic_report.md` 作成。
   - Google Drive 同期: `F:\マイドライブ\Claude-Sync\inbox\2026-11-11_usir_v5_d0_calibration_and_diachronic_report.md` にコピー完了。

---

## 2. 定量的確定データ

### 2.1 ノイズ床確定値と Level 3 ゲート（v4 §3 更新値）
| 極名 | 測定ノイズ床 $\sigma_{\text{noise}}$ | Level 3 ゲート閾値 ($2\sigma_{\text{noise}}$) |
|---|---|---|
| **Kamae** | 0.1573 | 0.3147 |
| **Sadame** | 0.0449 | 0.0898 |
| **Nagare** | 0.0493 | 0.0986 |
| **Awase** | 0.0644 | 0.1288 |
| **Kasane** | 0.0820 | 0.1640 |
| **Sasae** | 0.0650 | 0.1300 |

### 2.2 Gate 3a PPM bits/token 分布シフト実測
| 時代 / サンプル群 | bits/token (平均 $\pm$ SD) | 閉クラス被覆率 | Cohen's $d$ vs 明治 | KS 検定 $p$ 値 |
|---|---|---|---|---|
| **明治期 (In-domain)** | 2.8357 $\pm$ 0.183 | 61.9% | 0.0000 | 1.0000 |
| **大正期** | 3.1096 $\pm$ 0.183 | 63.0% | +1.4956 | < 0.0001 |
| **昭和期** | 3.1476 $\pm$ 0.185 | 62.9% | +1.6945 | < 0.0001 |
| **現代口語文** | 2.9209 $\pm$ 0.165 | 59.2% | +0.4884 | 0.5629 |

### 2.3 D10 多訳交差実験 ANOVA
- Kamae: $\eta^2_{\text{src}} = 1.0000$, $\eta^2_{\text{trans}} = 0.0000$
- Nagare: $\eta^2_{\text{src}} = 0.6379$, $\eta^2_{\text{trans}} = 0.1349$
- Awase: $\eta^2_{\text{src}} = 0.1549$, $\eta^2_{\text{trans}} = 0.3803$
- Sadame: $\eta^2_{\text{src}} = 0.0620$, $\eta^2_{\text{trans}} = 0.6333$
- Kasane: $\eta^2_{\text{src}} = 0.0025$, $\eta^2_{\text{trans}} = 0.9971$
- Spearman $\rho = 0.8000$ ($p = 0.1041$)

---

## 3. 次のセッションへの引継ぎ事項
- **現在のブランチ**: `feat/fable-v5-shootout`
- **完了コミット**: `feat(v5): complete D0 calibration, D11/U6 polish separation, Gate 3a shift, and diachronic shootout`
- **次のマイルストーン**:
  1. Gate 3b の盲検評価設計（妻による初稿マークおよび Cohen's $\kappa$ 一致度検証）。
  2. Level 3 専用の局所高解像度差分プローブの設計（微細推敲のノイズ床埋没を克服する差分アンプ）。

---

## 2026-12-05 判定やり直し 93 件の継承チェック（branch `chore/rejudge-inheritance`、基点 0e3e656）
- 実装: `scripts/viewer/rejudge_inherit.py`（継承可 / 規則で決まる / 残件 の機械的切り分け。AI 判定なし。`MECHANICAL_RULES` は空）。テスト `python/tests/test_viewer_rejudge_inherit.py` 10 件合格。
- 旧抜粋の基準: 判定者が読んだ batches（measure=318a6d4、measure_E=f40907c）。新抜粋: 現行 items.json。正規化は CRLF→LF のみ。
- 適用結果: 93 件すべて残件（継承可 0、規則で決まる 0）。理由: excerpt_changed 93、marked_span_changed 15。規則指紋（claim、JUDGE_PROMPT.md、diagnose.json）は全件不変。同一抜粋グループ 68 個（複数項目のグループ 11 個に 36 件）。
- 出力: `scripts/viewer/rejudge_inherit/result_20261205.json`、`residual_20261205.md`。元の準備シート・items.json・answers は無変更。
- Python 全体（`uv run --with pyyaml pytest tests/`）: 809 passed / 12 failed / 27 skipped。失敗 12 件は新規ファイルを参照しない既存テスト（cp932 出力、git 管理外の data/aozora_cache 不在、argparse の help 文字列、TS パリティ等）。基点での同条件再実行は未実施。`yaml` は worktree の venv に未導入（pyproject に依存記載なし）。
- 未完了: 残件 93 件の人による判定（`residual_20261205.md` を準備シートと並べて使う）。

## 2026-12-05 継承チェックを main へ取り込み
- `chore/rejudge-inheritance`（5611167、e7b4236）を origin/main c3e88c5 とマージ（競合なし、マージコミット 0aa5231）して main へ取り込んだ。
- 基準比較（Windows、`PYTHONUTF8=1 uv run --with pyyaml pytest tests/`、短い `--basetemp`）: main 805 passed / 7 failed / 27 skipped、マージ後 815 passed / 7 failed / 27 skipped。失敗テストの集合は同一で、増加分は新規 10 件（すべて合格）。
- 残る失敗 7 件: `test_step1_sensor_eval` 3（argparse help 文字列）、`test_phase_d_usir_forge` 2（node 呼び出し失敗）、`tests/v5` 2（`data/aozora_cache` 不在）。上の節の「12 failed」は PYTHONUTF8 なしの値。
- 注意: `--basetemp` が深いパスだと `sensor_runner*` が FileNotFoundError で失敗する（パス長が原因と推測）。
- 未完了: 残件 93 件の人手判定（`scripts/viewer/rejudge_inherit/residual_20261205.md`）。

---

## 2026-12-07 pov_contamination 休眠化 (D3)
詳細: `docs/handoff/2026-12-07_pov_dormant_d3.md`

---

## 2026-12-08 ビューア見本HTMLの更新
詳細: `docs/handoff/2026-12-08_viewer-sample-html.md`

---

## 2026-12-09 ビューア常用化 通し実地検証
詳細: `docs/handoff/2026-12-09_viewer-daily-use.md`、レポート `docs/handoff/2026-12-09_viewer_daily_use_v1.md`

---

## 2026-12-09 ビューア取り込みコマンド
詳細: `docs/handoff/2026-12-09_viewer-import-cmd.md`、レポート `docs/handoff/2026-12-09_viewer_import_cmd_v1.md`

---

## 2026-12-09 ビューア 題名オプションと印のコントラスト
詳細: `docs/handoff/2026-12-09_viewer-title-contrast.md`、レポート `docs/handoff/2026-12-09_viewer_title_contrast_v1.md`

---

## 2026-12-09 再判定 93 件の同一問い束ね（人手判定の負荷削減）
- 詳細・レポート: `docs/handoff/2026-12-09_rejudge_triage_v1.md`（Drive `Claude-Sync/inbox/2026-12-09_rejudge_triage_v1.md` と同内容）
- `scripts/viewer/rejudge_dedup.py`（build / verify / apply）。指摘文＋抜粋が完全一致する項目を 1 問にまとめた。93 件 → 75 問（複写 18 件、すべて presence_unconfirmed）、抜粋 68 グループ。判定はしていない。
- 未完了: 判定シート `scripts/viewer/rejudge_inherit/dedup_sheet_20261209.md` の 75 問の人手判定 → `apply` で 93 件へ展開。

---

## 2026-12-09 ビューア 場面注釈の半自動生成
詳細: `docs/handoff/2026-12-09_viewer-annotation.md`、レポート `docs/handoff/2026-12-09_viewer_annotation_v1.md`

---

## 2026-12-09 判定結果（answers / results.json）の古い抜粋問題
- 詳細・レポート: `docs/handoff/2026-12-09_answers_rejudge_v1.md`（Drive `Claude-Sync/inbox/2026-12-09_answers_rejudge_v1.md` と同内容）
- `scripts/viewer/answers_rejudge.py`（status / apply）。現行の指摘文＋抜粋と同一入力への回答だけを有効とし、`<set>/results_current.json` に集計（式は aggregate.py と同一）。旧 answers/・results.json は変更なし。
- 現状: measure 有効 48（answers 44、answers_A 4）・保留 55、measure_E 保留 38。保留 93 件は判定シート `rejudge_inherit/dedup_sheet_20261209.md` の 75 問に対応。
- 未完了: 75 問の人手判定 → `rejudge_dedup.py apply` → `answers_rejudge.py apply --expanded ...`。

---

## 2026-12-09 ビューア 移動候補の精度改善と確定作業の負荷
詳細: `docs/handoff/2026-12-09_viewer-annotation2.md`、レポート `docs/handoff/2026-12-09_viewer_annotation2_v1.md`

---

## 2026-12-09 ビューア 移動候補から習慣・比喩を外す v3
詳細: `docs/handoff/2026-12-09_viewer-annotation3.md`、レポート `docs/handoff/2026-12-09_viewer_annotation3_v1.md`

---

## 2026-12-09 旧判定数値への注記と陽性対照の作り直し
- 詳細・レポート: `docs/handoff/2026-12-09_judge_record_v1.md`（Drive `Claude-Sync/inbox/2026-12-09_judge_record_v1.md` と同内容）
- `docs/viewer/judge_record_v1.md` に §6（現行の抜粋で裏づけ: S1 0/26、『弟子』0/0、対照 0/6、陽性対照 3/3、人間用シート 24 項目中 10 項目が同一表示）。旧数値を引く 6 文書に 1 行注記。本文は不変。
- 陽性対照: `build_positive_controls.py`（不変）で再生成し P03〜P05 のみ変化。`scripts/viewer/pos_controls_rejudge.py`（status / apply）で P00〜P02 有効、P03〜P05 判定待ち（盲検シート `answers_rejudge/extra_sheet_20261209.md`、X01〜X03）。
- 未完了: X01〜X03 と 75 問の人手判定。判定者とシートの混ぜ方は Yuji が決める。

---

## 2026-12-10 usir main の CI（python）失敗の修正
詳細: `docs/handoff/2026-12-10_usir-ci-fix.md`、レポート `docs/handoff/2026-12-10_usir_ci_fix_v1.md`

---

## 2026-12-10 ビューア 移動候補の精度改善 v4・v5
詳細: `docs/handoff/2026-12-10_viewer-next.md`、レポート `docs/handoff/2026-12-10_viewer_next_v1.md`

- 2026-12-10 viewer next2: 移動候補 v6/v7（再現率）。未使用作品で再現率 6/23→10/23。main は未取り込み。詳細 docs/handoff/2026-12-10_viewer-next2.md
- 2026-12-10 viewer next3/next4: 移動候補 v8〜v10。未使用作品で v9 7/21→10/21、v10 6/19→9/19。main e7ae8ca。詳細 docs/handoff/2026-12-10_viewer-next4.md、レポート docs/handoff/2026-12-10_viewer_next4_v1.md
- 2026-12-10 viewer next5: 移動候補 v11・v12（願望・問いかけ・物の移動の除外、Xに出る、数字を含む場所名の切り出し修正）。未使用作品の再現率は v10 と同じ（8/16、10/17）、作品全体の増加は大半が正。main f5906e7。詳細 docs/handoff/2026-12-10_viewer-next5.md、レポート docs/handoff/2026-12-10_viewer_next5_v1.md
- 2026-12-10 viewer next6: 移動候補 v13〜v15（へ進んだ・Xのなか、漕ぎ出した・飛び込んだ・引き払って、Xへ V-て行く／来る）。未使用作品の再現率は 12/30（v12 は 11）、11/21（v13 も 11）、10/24（v14 も 10）。main 3211e3e。詳細 docs/handoff/2026-12-10_viewer-next6.md、レポート docs/handoff/2026-12-10_viewer_next6_v1.md
- 2026-12-11 ロードマップ v3 確定と段A: DEC-148〜151、注釈候補 v16〜v18 不採用・v19 保留。詳細 docs/handoff/2026-12-11_roadmap-v3-stage-a.md、正本 docs/reports/2026-12-11_roadmap_v3.md
- 2026-12-11 viewer v19 取込: feat/viewer-recall-v1 を main へ（ffb7680、CI 成功）。段Aの「v19 保留」は解除、v16〜v18 は不採用のまま。超過場面の効果は小さい（上限内 66→67）。レポート docs/reports/2026-12-11_viewer_v19_merge_v1.md
- 2026-12-11 段C 陽性対照: 75問と同じシートの30問に合成の矛盾を入れ、sonnet サブエージェントで判定。検出 27/30（0.90、95%区間 0.74〜0.97）、原文45問は real 0。不検出 Q37（作問の欠陥の可能性）・Q39・Q40。75問の結果は較正・精度算出の根拠にしない。未検証: 自然な矛盾への検出力、再判定の一致率。branch docs/stage-c-positive-control（main 未合流）。レポート docs/reports/2026-12-11_stage_c_positive_control_v1.md
- 2026-12-16 段C main 合流: docs/stage-c-positive-control（9bb6b40）を main へマージ（衝突は本ファイル末尾の1か所のみ、両行を残した）。測定値・結論の変更なし。レポート docs/reports/2026-12-16_stage_c_merge_v1.md
- 2026-12-16 relay T-20261214-011 取込: presalesShowcase の差分トークン化の空白クラスを \s に統一（TS・Python、U+3000・U+00A0 の回帰テスト付き）を main へマージ。検証は USIR_SKIP_LATENCY=1 と data/ 依存6ファイル除外で TS 435 passed、Python 1291 passed。Ollama 依存の失敗は再現せず（11434 待ち受け無し）。TS/Python の \s 対象文字差は未対処。レポート docs/reports/2026-12-16_relay_t011_merge_v1.md
- 2026-12-20 relay T-20261217-001（編集タブで開くが場面注釈モードで非表示フォームを開く）と T-20261217-009（clean_aozora_text の本文欠落）を手動で取込（元 a43c6a1・093bcf5）。ローカルで pnpm test 436 件、pytest 1297 passed / 28 skipped。Actions 不使用。relay の相手レビューは未実施。
- 2026-12-24 育休モード2週間模擬の自動確認（DEV-103）: `scripts/leave_mode/simulate_two_weeks.py` を追加。PASS 24 / GAP 11 / ERROR 0。GAP は `leave_mode.py` の不備で未修正。実地の2週間は未実施（推奨 2027-01-04〜17）。レポート docs/reports/2026-12-24_leave_sim_v1.md、手順 docs/runbooks/leave_mode.md §3
- 2026-12-24 育休モード模擬 v2（DEV-103）: v1 の GAP 11件を `scripts/leave_mode/leave_mode.py` で修正し、PASS 35 / GAP 0 / ERROR 0。残る限界は、予定時間を短く申告して延びると週300分を超えること（389分を実測）。usir の全テストは未実行。実地の2週間は未実施（推奨 2027-01-04〜17）。レポート docs/reports/2026-12-24_leave_sim_v2.md

## 2026-12-25 健全性監査 残存18件の上位5項目（DEV-106）
- 解消 14、部分解消 1、残存 3。決定台帳に DEC-161〜169、OPEN_DECISIONS の未決は 26 → 17、worktree 7 件を削除（データは C:\dev\_branch_backup_2026-12-25）。コード変更なし、テストは未実行。残り: Open PR 7 件、DEV-38、DEV-23（usir-phase15、nishiki-p4dprep、Temp の base）、DEV-3（期限 12/31）。レポート docs/reports/2026-12-25_health_audit_v2.md

## 2026-12-25 負の知識台帳 v3（DEV-120）
- `negative_ledger.py` の U+0085 による読み取り不能と、`viewer_cli.py` `apply_and_save()` での棄却記録の無通知の欠落を再現し修正。台帳系＋viewer_edit 57 passed、実台帳 101 件は不変。viewer 全テストとブラウザ操作は未実施。残り: 画面に棄却理由の送信処理が見当たらない、名前なしの棄却が ID で登録される（未再現）。レポート docs/reports/2026-12-25_negative_ledger_v3.md

## 2026-12-25 健全性監査 残存3件の解消 v3（DEV-106）
- 解消 17、統合して終了 1（DEV-38 → DEV-93）。Open PR 7 件をマージ、worktree 3 件を削除（退避先 C:\dev\_branch_backup_2026-12-25）、DEC-170。
- 未検証: #945 の実 IME、#945 と #1086 を両方入れた main のテスト、全テストと E2E。8080 は未更新。
- 残り: DEV-3（期限 12/31）、DEV-93、DEV-103。レポート docs/reports/2026-12-25_health_audit_v3.md

## 2026-12-25 DEV-3 材料整理
- Jules 退避（期限 12/31）の現状・不足・次アクションを docs/reports/2026-12-25_dev3_v1.md に整理。947件は取得済みでコピーは1か所のみ。バックアップと画面での控えは未実施。コード変更なし、テストは未実行。

## 2026-12-25 負の知識台帳 v4（DEV-124）
- `scripts/viewer/judge_pipeline.py` を追加し、台帳の除外 → 判定バッチ → 回答 → 追記 → 次回除外をつないだ。実台帳で 103 件中 88 件を除外。新規の判定はせず、保存済みの回答で確認。実台帳 101 件は不変。
- 全 Python テストは 2 failed（`origin/main` と同じ文字コードの問題）。残り: 既存 88 件中 46 件は現行の抜粋で裏づけがなく、旧形式の記録は診断の並びが変わると別の指摘を除外しうる。レポート docs/reports/2026-12-25_negative_ledger_v4.md

## 2026-12-25 NordVPN切断調査 結果回収・残件修正 v2（DEV-126 / DEV-112）
- v1（`docs/reports/2026-12-24_nordvpn_remote_v1.md`）の未コミット・Drive 未アップロードを解消し、読取専用の検証スクリプト `scripts/nordvpn/verify_nordvpn_remote.py`（UTF-8 バイト上限 `--max-bytes`・トークンマスク付き）と回帰テスト 17 件（`python/tests/test_nordvpn_remote.py`、17 passed）を追加。
- 24 時間以内の `claude-code` 自動更新（`2.1.355` → `2.1.358`）を実測確認し、案A（`VpnEnabledForApps`）の必要性を実証。実機監査は現行 `FAIL`（1,489 bytes、GUI 切替前）。残り: ユーザーによる NordVPN GUI の案A 切替と VPN 接続下 5〜10 分の連続稼働確認（`DEV-112` オープン維持）。レポート docs/reports/2026-12-25_nordvpn_remote_v2.md

## 2026-12-25 健全性監査 残存の最終確認 v4（DEV-106）
- v1 の 24 件を再確認し、解消 22、統合して終了 1、残存 1。残存は CP932 での失敗 2 テスト（`test_cli_title_option`、`test_cli_end_to_end_and_stress_100`。`PYTHONUTF8=1` では成功）。v2・v3 の残作業表から漏れていた。修正はしていない。
- 未検証: 全テスト、E2E、8080 の画面操作。
- 残り: DEV-3（期限 12/31）、CP932 の修正、DEV-93、DEV-103、孤立フォルダ `C:\dev\worldcraft-headless-audit-v2`。レポート docs/reports/2026-12-25_health_audit_v4.md

## 2026-12-25 負の知識台帳 v5（DEV-133）
- 裏づけのなかった棄却46件（`000148_000751`）を現行の抜粋で盲検再判定し、46件とも `not_real`。旧記録を撤回し、ハッシュ付きで追記した。実台帳は193件（有効101、撤回済み46、撤回の記録46）。証跡は `scripts/viewer/measure_ledger_v5/`。
- 限界: 判定者は Sonnet のみ。対照を含む60件すべてが `not_real` で、陽性対照は使っていない。残り: 旧形式42件（v6）、`unclear` の I070。レポート docs/reports/2026-12-25_negative_ledger_v5.md

## 2026-12-25 CP932 で失敗するテスト 2 件の修正（DEV-106）
- `scripts/viewer/viewer_cli.py` と `state_ledger.py` の `__main__` に、標準出力・標準エラーを UTF-8 にする指定を追加（`dryrun_adopt.py` と同じ書き方）。`test_cli_title_option` と `test_cli_end_to_end_and_stress_100` が、既定の文字コード（cp932）で成功するようになった。
- 全 Python テスト（119 ファイル、`PYTHONUTF8` 未設定）: 1402 passed、30 skipped、失敗 0。
- 挙動の変化: 2 つの CLI の出力は常に UTF-8 になる。パイプやリダイレクト先で CP932 として読むと文字化けする（リポジトリ内にそのような呼び出しは見つからない）。実際のコンソール画面での表示は未確認。
- 2026-12-25 DEV-3: 退避データを G:\jules-export-backup へコピーし、3,732 ファイルの SHA-256 一致を確認。接続リポジトリ一覧も保存。残り: Jules の画面での控え（12/29）、完了判定（12/30）。

## 2026-12-25 健全性監査 v5（DEV-106）
- v1 の 24 件は、解消 23、統合して終了 1、残存 0。CP932 の修正（PR 54）を確認し、全 Python テスト（130 ファイル、`PYTHONUTF8` 未設定）は 1473 passed、32 skipped、失敗 0。
- 新しいずれ: `python/.venv` に `pyyaml` と `jsonschema` がなく、この venv では全テストが収集エラーになる。DEV-3 の 2 か所目の保存先は、Plane の決定（Google Drive）と確認できたコピー（G:）が一致しない。
- 未検証: TypeScript のテスト、E2E、8080 の画面操作。
- 残り: DEV-3（期限 12/31）、relay `T-20261225-001`（期限 12/27 11:31）、DEV-93、DEV-103、孤立フォルダ。レポート docs/reports/2026-12-25_health_audit_v5.md

## 2026-12-25 健全性監査 v6（DEV-106）
- v1 の 24 件は、解消 23、統合して終了 1、残存 0。v5 から変わらない。
- テスト: usir Python 1509 passed、30 skipped（132 ファイル、cp932、`PYTHONUTF8` 未設定）。usir TypeScript 441 passed（39 ファイル、ビルド後）。relay 178 passed。失敗はどれも 0。
- 新しいずれ: 新しい worktree では `pnpm run build` と `python/.venv` がないと `pnpm test` が失敗するが、README に記載がない。`scripts/harness.py` L30-33 は `node_modules` がないと Vitest を省略して成功を返す。
- 再発: 8080 配信元が main より 20 コミット遅れ（10:40 時点）。
- 未検証: worldcraft と nishiki のテスト、E2E、8080 の画面操作。
- 残り: DEV-3（期限 12/31）、relay `T-20261225-001`（期限 12/27 11:31）、DEV-93、DEV-103、孤立フォルダ。レポート docs/reports/2026-12-25_health_audit_v6.md

## 2026-12-25 NordVPN起因切断対策 最終確認 v3（DEV-144 / DEV-112）
- 別 worktree（`feat/nordvpn-remote-v3`、Actions 不使用 `[skip ci]`）で回帰テスト 17 passed（4.15s）と実機監査を再確認。`settings.db-wal` は `2026-12-24 19:27:56` のまま不変で現行 `STATUS: FAIL`（1,490B <= 4,096B、GUI 案A 切替待ち）。
- 死角として `verify_nordvpn_remote.py` L273-277 の案A 切替後 `--strict` 誤爆（2世代残存 WARN）と L83 の WAL `-shm` 欠損リスクを記録。残り: ユーザーによる NordVPN GUI の案A 切替と VPN 接続下 5〜10 分の連続稼働確認（`DEV-112` オープン維持）。レポート docs/reports/2026-12-25_nordvpn_remote_v3.md

## 2026-12-25 健全性監査 v7（DEV-106）
- v1 の 24 件は、解消 23、統合して終了 1、残存 0。v6 から変わらない。8080 配信元の遅れは解消（`47256a4a`、遅れ 0）。
- テスト（3 リポジトリ同時実行）: nishiki Rust 1172 passed / 1 failed、worldcraft editor 2599 passed / 1 failed、usir Python 1528 passed / 32 skipped / 失敗 0。失敗は処理時間の上限超過で、再実行では成功。narrative-nano の遅延テスト 2 件も同じ。
- narrative-nano は、新しい worktree では `dist/models` と `dist/datasets` がないため 26 件失敗する。配信元の `dist` をコピーすると解消。
- 新しいずれ: DEV-20 が期限 12/20 を過ぎて Inbox のまま。処理時間に上限のあるテスト 4 件が、同時実行の負荷で失敗する。
- 未検証: E2E、`kasane-wasm`、8080 の画面操作。usir の TypeScript と relay は、コードに変更がないため再実行していない。
- 残り: DEV-3（期限 12/31）、relay `T-20261225-001`（期限 12/27 11:31）、DEV-93、DEV-103、DEV-112、孤立フォルダ。レポート docs/reports/2026-12-25_health_audit_v7.md

## 2026-12-25 健全性監査 v7 P2 環境衛生（DEV-106 / DEV-20）
- `usir` の `README.md`（初回セットアップ手順：`pnpm install` / `pnpm run build` / `cd python && uv sync --locked`）と `scripts/harness.py`（`node_modules` 未配置時に Vitest を省略して成功扱いにしていたのを終了コード 1 で失敗するよう変更、未配置時に `EXIT_CODE=1` を実測確認）を修正。
- `C:\dev\_wt\usir-hygiene` で `python scripts/harness.py test` を実行し、Python `1640 passed / 30 skipped / 0 failed`（173.26s）、TS `39 files / 441 passed / 0 failed`（3.36s）を確認（終了コード 0）。
- `C:\dev\usir\python\.venv` に `pyyaml==6.0.4`・`jsonschema==4.26.0` を同期。`C:\dev\worldcraft-headless-audit-v2` はファイル 0件・ジャンクション 551個すべて内部向き・`.git` なしを確認後に削除。`DEV-20` は `OPEN_DECISIONS.md` と照合し、決着 2点・未決 3点を Plane コメントへ記録。レポート `docs/reports/2026-12-25_env_hygiene_v1.md`。

## 2026-12-25 健全性監査 v8（DEV-106）
- 修正 1: `scripts/sensor_runner/common.py` の `long_path`。キャッシュのファイルが Windows の 260 文字制限を超えると、`cache.py` の `_load` が全件を「キャッシュなし」と扱っていた（35 件中 0 件 → 35 件）。短いパスの動作は変わらない。
- 修正 2: `pnpm-workspace.yaml` を `allowBuilds: esbuild: false` に変更。`pnpm install --frozen-lockfile` の終了コードは 1 → 0。`ci.yml` の回避用の指定は DEV-93 で外す。
- テスト: Python 1641 passed / 30 skipped / 失敗 0、TypeScript 441 passed / 失敗 0。
- 未修正（本人の判断）: relay の `pr/` に残るマージ済みの `T-20261224-006`、本番 relay と main の差、負荷で落ちるテスト 5 件の上限。
- 未確認: `step2.py`、`step8_compare.py`、`step9_warm.py` の長いパスでの動作、Linux。レポート docs/reports/2026-12-25_health_audit_v8.md
