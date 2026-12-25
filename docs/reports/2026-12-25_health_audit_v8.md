# 健全性監査 v8（2026-12-25）

Plane: DEV-106。前回は `2026-12-25_health_audit_v7.md`。v7 の P2 環境衛生は `2026-12-25_env_hygiene_v1.md`（PR 73）で処理済み。

## 0. 合格ライン（測定前に固定。以後変更しない）

| # | 対象 | 合格ライン |
|---|---|---|
| G1 | 監査 | v1 の 24 件、v7 §4 のずれ 8 件、env_hygiene §2 の限界 3 件のすべてに、今回の根拠か「再測定していない」の明記がある |
| G2（主判定） | usir の長いパス | ファイルの絶対パスが 260 文字を超える場所で、(a) `test_default_model_id_is_the_seed_annotator_and_not_unspecified` が修正前は失敗、修正後は成功 (b) コミット済みの L2 キャッシュを `Cache` で全件読め、読めない件数が 0 (c) 短いパスでは、読める件数と内容が修正前と同じ |
| G3 | usir の `pnpm install` | 新しい worktree の `pnpm install --frozen-lockfile` が、修正前は終了コード 1、修正後は 0。`pnpm-lock.yaml` の差分 0 |
| G4 | usir の全テスト | 追従後の main の上で、Python と TypeScript の失敗 0 件 |
| G5 | 範囲 | 既存テストのしきい値と制限時間を変えない。自動投入・自動マージの範囲を変えない |

G2 を満たさない場合は「主判定未達」と書く。
