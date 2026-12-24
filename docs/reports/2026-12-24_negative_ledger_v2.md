# 負の知識台帳 v2：実データ投入と除外条件の検証 (2026-12-24)

Plane: `DEV-107` / ブランチ: `feat/negative-ledger-v2`（起点 `origin/main` `23e0952`） / GitHub Actions: 不使用（`[skip ci]`、別 worktree でのローカル検証のみ）

## 1. 結論
1. **実データ 101 件を Append-only 負の知識台帳（`docs/viewer/real_negative_ledger.jsonl`）へ投入し、整合性検証（SHA-256 ハッシュ連鎖）を通過した**:
   - 内訳: ブラインド評価済み診断誤検知 88 件（8 作品: S1=35, S2=24, S3=29、`scripts/viewer/measure/` 実データ）、実本文からの人物・移動候補棄却 8 件（人物 1・移動 7）、過編集ガード 5 件（作品固有 3・全作品共通 2）。
   - `verify_ledger()` 結果: `ok=True`, `count=101`, `active_count=101`, `head_sha256=3902f6f2...`（ファイルサイズ 68,568 bytes）。
2. **除外条件の実効性と「座標系ズレ」「ガード粒度」の 2 大実運用リスクを実データで実証した**:
   - **診断除外**: `rule + ref` 主キー（`scene` 省略）により、`scene_base=0`（計測経路）と `scene_base=1`（ビューア経路）の双方で **88/88 件（100.0%）一致・除外**、対照群 C（14 件）＋ `unclear`（1 件）に対する **誤爆 0/15 件（0.0%）**、未投入ホールドアウト作品 `data_E/000119_001738` への **他作品漏洩 0/44 件（0.0%）** を確認した。一方、`scene`（0-indexed）を併記するとビューア経路（`scene_base=1`）で **35/35 → 0/35 件（100% 取りこぼし）** となる座標系ミスマッチを実測で特定した。
   - **人物・移動候補除外**: 全 9 作品で人物 34→33（対象 1/1 除外、誤爆 0/33）、移動 42→35（対象 7/7 除外、誤爆 0/35）を確認した。
   - **過編集ガード**: 実改稿ペア 439 件（`real_revision_pairs_v1_1.jsonl`）と 1 か所誤字修正 100 件で検証した結果、精密スコープ設計のガードは **通常改稿モード誤爆 0/439 件（0.0%）・1 か所誤字修正誤爆 0/100 件（0.0%）** で、AI 口調混入 30/30・漱石当て字『這入→入』18/18・局所校正過剰改変 30/30 を 100% 捕捉した。対照的に、粗い汎用ガード（`云→言` + 無条件 `max_edit_ratio=0.10`）は実改稿の **180/439 件（41.0%）を誤爆** した。
3. **Windows 環境の CLI エンコーディング不具合を最小修正**:
   - `scripts/viewer/negative_ledger.py` の `main()` で `stdout`/`stderr` を UTF-8 へ再構成し、`PYTHONUTF8=1` 未指定の Windows 環境でも `test_negative_ledger_cli_roundtrip` が通過することを確認した（`DEV-87` で報告されていた既存失敗を解消）。

## 2. 投入実データの内訳（`docs/viewer/real_negative_ledger.jsonl`）

| 区分 | `kind` / `target_type` | 件数 | 出典（リポジトリ実在データ） | スコープ・設計方針 |
|---|---|---:|---|---|
| 診断誤検知 | `rejection` / `diagnostic` | 88 | `scripts/viewer/measure/items.json` + `answers/batch_*.json`（`verdict="not_real"`, C 群除外） | `scope="work"`, `match={rule, ref}`（座標系非依存） |
| 人物・移動棄却 | `rejection` / `person`,`move` | 8 | `scripts/viewer/data/` 9 作品への `annotation_suggest.suggest()` 実出力 | `scope="work"`, 人物 1（`御二人`）＋移動 7（`両耳の方` 等） |
| 過編集ガード | `over_edit` / `rewrite` | 5 | `real_revision_pairs_v1_1.jsonl` 実測傾向 + AI 口調/局所校正境界 | `scope="work"` 3 件（`這入→入` 等）+ `scope="global"` 2 件 |
| **合計** | — | **101** | — | `verify_ok=True`, 改ざん検出・`supersede` 対応 |

作品別診断誤検知件数（計 88 件）: `000148_000751` 46 件、`000035_000301` 9 件、`000129_000689` 8 件、`000050_003586` 6 件、`000081_000456` / `001383_056643` / `001801_001786` 各 5 件、`001798_056779` 4 件。

## 3. 除外条件の定量検証結果

### 3.1 Phase A: 診断誤検知除外・座標系監査・Zero Cross-Work Leakage
| 検証項目 | 対象件数 | 除外（捕捉） | 誤爆 / 漏洩 | 判定 |
|---|---:|---:|---:|---|
| `ref` 主キー一致（`scene_base=0` 計測経路） | 対象 88 / 非対象 15 | 88/88 (100.0%) | 0/15 (0.0%) | 合格 |
| `ref` 主キー一致（`scene_base=1` ビューア経路） | 対象 88 / 非対象 15 | 88/88 (100.0%) | 0/15 (0.0%) | 合格 |
| ライブ連携（`000148_000751` `build_items` / `build_viewer`） | 61 件中 | 21 件（`STATS` と一致） | 0 件 | 合格（注1） |
| 座標系監査（`scene=0-indexed` 併記 S1=35 件） | base=0 / base=1 | base=0: 35/35 / base=1: **0/35** | — | **構造リスク実証** |
| ホールドアウト漏洩（未投入 `data_E/000119_001738`） | 44 件 | 0/44 | **漏洩 0 件** | 合格 |

注 1: `000148_000751` 単独ビルドでは S1=9 件 + S2=8 件（全 17 件一致）に加え、S3 ランダムサンプル 30 件のうち全体計測時と一致した 4 件の計 21 件が除外された。

### 3.2 Phase B: 人物・移動候補除外（全 9 作品）
- 人物候補: 34 → 33（除外 1/1: `000148_000751` の総称 `御二人`、正当候補への誤爆 0/33）。
- 移動候補: 42 → 35（除外 7/7: `両耳の方` / `日学校` / `留守番` / `青光の中` / `北` / `南` / `岸の方`、正当候補への誤爆 0/35）。

### 3.3 Phase C: 過編集ガードの実改稿 439 件・誤字修正 100 件・過編集監査
| 条件 / データセット | 母数 | 発火（遮断） | 率 | 解釈 |
|---|---:|---:|---:|---|
| 精密ガード（通常改稿 `rule=None`）× 実改稿全件 | 439 | 0 | **0.0%** | 誤爆ゼロ（`global` / `000148_000751` 双方） |
| 精密ガード（`rule="local_proofread"`）× 1 か所誤字修正 | 100 | 0 | **0.0%** | 正当な最小修正への誤爆ゼロ（`qe_guard_v1` は 12.5%） |
| 精密ガード（`rule="local_proofread"`, `max_edit_ratio=0.35`）× 実改稿全件 | 439 | 111 | 25.3% | 同仮名遣い 405 件でも 102 件（25.2%）。自由改稿へ適用禁止の根拠 |
| 粗い汎用ガード（`云→言` + 無条件 `max_edit_ratio=0.10`）× 実改稿全件 | 439 | 180 | **41.0%** | 同仮名遣い 39.3%・異仮名遣い 61.8% が誤爆 |
| 捕捉率（TP）: AI 口調混入 / 漱石『這入→入』 / 局所校正過剰改変 | 30 / 18 / 30 | 30 / 18 / 30 | **100.0%** | 登録済み失敗パターンは全件捕捉 |
| 取りこぼし（FN）: 1〜2 字否定反転（`ていた。→ていなかった。`） | 13 | 0 | **0.0%** | 表層・編集率ガードでは検知不能 |
| 取りこぼし（FN）: 未登録の表記現代化（`qe_guard_eval.MODERN` 他語） | 39 | 0 | **0.0%** | ブラックリスト型の本質的限界 |

### 3.4 Phase D: Append-only 非破壊性・撤回・改ざん検出・スケーリング
- `supersede` 追記後の既存バイト列完全一致: `True`（`active_count`: 101 → 100、撤回対象 `御二人` のみ復帰）。
- 1 語書き換えに対する改ざん検出: `True`（`entry_sha256` 不一致で検出・追記拒否）。
- 連続追記スケール実測（毎回 `verify_ledger` + `os.fsync`）: 100 件 `0.678s`（6.8ms/件）、250 件 `1.915s`（7.7ms/件）、500 件 `4.655s`（9.3ms/件、累積 $O(N^2)$）。500 件一括 `verify=10.40ms`、`compile=2.28ms`。

## 4. 変更ファイルと検証コマンド
- `scripts/viewer/negative_ledger.py`（Windows CLI の UTF-8 出力再構成を追加）
- `scripts/viewer/negative_ledger_v2_eval.py`（新規: 実データ投入＋Phase A〜D 定量検証ハーネス）
- `docs/viewer/real_negative_ledger.jsonl`（新規: 実データ 101 件投入済み Append-only 台帳）
- `python/tests/test_negative_ledger_v2.py`（新規: 5 テストで実データ台帳・Phase A〜D を自動検証）
- `docs/reports/2026-12-24_negative_ledger_v2.md`（本レポート）

| 検証対象 | コマンド | 結果 |
|---|---|---|
| 負の知識台帳 v1+v2（既定文字コード） | `uv run --locked pytest tests/test_negative_ledger.py tests/test_negative_ledger_v2.py -q` | 14 passed in 10.34s（exit 0） |
| ビューア＋台帳全回帰（`PYTHONUTF8=1`） | `uv run --locked pytest tests/test_viewer_*.py tests/test_ledger_structure.py tests/test_negative_ledger.py tests/test_negative_ledger_v2.py -q` | 551 passed, 1 skipped in 29.14s（exit 0） |
| 実データ投入・全指標再現 | `uv run --locked python ../scripts/viewer/negative_ledger_v2_eval.py` | exit 0（`verify_ok=True`, 101 件） |

## 5. 自己監査（死角・誤爆・取りこぼし・限界）
1. **誤爆（False Positive）**:
   - `max_edit_ratio` ガードは `rule="local_proofread"` 等のタスク識別子で厳格にスコープ限定しない限り、作者の正当な大幅推敲（実改稿の 25.3%〜41.0%）を誤って遮断する。
   - 汎用的な古語保護（`before_pattern="云", after_pattern="言"`）は異版・現代語版改稿で高頻度誤爆するため、必ず `scope="work"` かつ作品固有の確定当て字に限定すべきである。
2. **取りこぼし（False Negative）**:
   - **座標系ズレ**: 診断除外の `match` に `scene` を入れると、`scene_base=0`（計測）と `scene_base=1`（ビューア）で 100% 取りこぼす。`rule + ref` 主キー運用を規約化する必要がある。
   - **サンプリング依存（S3）**: `cand_presence` のように乱数サンプリングされる候補は、母集団（全作品 vs 単作品）が変わると別項目が抽出され未登録分が通過する。
   - **ブラックリスト型の限界**: 1〜2 文字の意味反転（0/13）や未登録の表記現代化（0/39）は検知できない。意味保全の検証は負の知識台帳単独では完結しない。
3. **性能・運用上の制約**:
   - `append_entry()` は毎回全行走査 + `os.fsync()` を行うため、500 件連続追記で 4.655 秒かかる。1 ファイル数千件規模へ成長した場合は末尾ハッシュキャッシュまたは作品別ファイル分割が必要。
   - GitHub Actions は不使用条件（`[skip ci]`）のため、CI ランナー上での実行は未実施。
