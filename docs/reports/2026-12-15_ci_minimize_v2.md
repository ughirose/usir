# CI最小化 v2 (2026-12-15)

## 状況(このレポート作成時点)
- 5リポのPRを作成済み。**mainへのマージは未実施**(自動実行が権限確認で止まったため、ユーザーの許可待ち)。
- PR: worldcraft#970 / nishiki#10 / personal-erp#79 / usir#11 / kasane#12(いずれも ughirose/、head=claude/ci-minimize-1215)
- CIは一度も実行していない(Actions枠使い切り)。ローカル検証のみ: 全YAMLをPyYAMLで解析OK、`pull_request:` 0件。
- マージ時は squash + タイトルに `[skip ci]` を付けて、マージ自体でCIが走らないようにする予定。
- 予算$0設定には触れていない。アクセス不可リポなし。

## worldcraft: 全ワークフロー(実際は6本)の扱い
| ファイル | 変更後トリガー | 区分 |
|---|---|---|
| editor-ci.yml(+onnx-verify) | workflow_dispatch のみ | 手動 |
| nishiki-pr-audit.yml | workflow_dispatch のみ | 手動 |
| perf-benchmark.yml | workflow_dispatch のみ | 手動 |
| root-perf.yml | workflow_dispatch のみ | 手動 |
| typecheck-refs.yml | main push + 手動(docs/**・*.md・.github/workflows/** のみの変更はスキップ) | 自動(最小) |
| release-cli.yml(依頼の5本に無い6本目) | cli-v* タグ + 手動(変更なし) | 既存のまま |

依頼の5本は全て対象。漏れはなし。6本目 release-cli はタグ/手動のみで元々PR・main pushでは動かないため変更不要。

## docsだけのPRでCIが回らないか
- PR: `pull_request` トリガーが全5リポから消えるため、docsだけのPRでもCIは一切起動しない。
- main push(マージ後): worldcraft/nishiki/personal-erp/kasane の自動ジョブに `paths-ignore`(docs/**, **/*.md, .github/workflows/**)を追加。docs・md・ワークフローだけのpushは走らない。
- 例外: **usir** の ts ジョブは paths-ignore を付けていない。relay が main の全コミットの結果を読む前提(ci.yml のコメント)のため。usirは public リポで分数は課金対象外。
- 未検証: paths-ignore の挙動は実Actions上では未確認(CI未実行)。

## 未確認・残リスク
- ブランチ保護の required status checks はghトークンの不具合で確認できていない。PRにCIが無いと必須チェックで詰まる可能性。
- usir の python ジョブは main で自動実行されなくなった。
- nishiki-pr-audit は手動実行ではPR差分監査ステップが走らない(リンカ監査のみ)。
- kasane は旧定義が全ブランチpushで起動するため、PRブランチのpushで1回走った可能性がある(未確認)。
