# CI最小化 v1 (2026-12-15)

## 目的
GitHub Actions無料枠2,000分が100%使用済み。PRごとのCIを止め、mainに入ったときだけ最小限回す。重いジョブは手動(workflow_dispatch)のみ。予算$0設定には触れていない。

## 対象リポとアクセス
worldcraft / nishiki / personal-erp / usir / kasane の5リポすべてアクセス・push可。アクセス不可リポなし。
各リポのブランチ `claude/ci-minimize-1215` にコミット(PR・mainへの直接pushはしていない)。マージ後に効果が出る。

## 変更後のトリガー
| リポ | main push で自動 | 手動のみ (workflow_dispatch) |
|---|---|---|
| worldcraft | typecheck-refs | editor-ci(+onnx-verify) / perf-benchmark / root-perf / nishiki-pr-audit。release-cli は変更なし(cli-v* tag と手動) |
| nishiki | ci.yml: rust | ci-heavy.yml: wasm, cm6 / nishiki-pr-audit |
| personal-erp | ci.yml: backend, frontend(lint・typecheck・test) | ci-heavy.yml: frontend-e2e(build+Playwright), docker / nishiki-pr-audit |
| usir | ci.yml: ts (mainのみ。`ci/**` と PR を削除) | ci-heavy.yml: python |
| kasane | ci.yml: rust (全ブランチpush→mainのみ) | ci-heavy.yml: wasm, cm6 |

共通: 全ワークフローから `pull_request:` を削除(grepで0件)。ジョブの中身は変更せず、手動分は別ファイルへ移しただけ。personal-erpのbackend/frontendには timeout-minutes: 20 を追加。usirのmain concurrencyは cancel-in-progress: false(元コメントの「mainの実行は取り消さない」に合わせた)。

## 手動実行の方法
Actionsタブで対象ワークフロー(`CI (heavy, manual)` など)を選び "Run workflow"。

## 注意・未確認
- ブランチ保護の required status checks は、ghトークンが無効で確認できていない(未確認)。PR CIを止めるため、必須チェックが設定されているとマージがブロックされる可能性がある。要確認。
- kasane は旧定義が全ブランチpushで起動するため、このブランチのpush自体で1回CIが走る可能性がある。
- usir の python ジョブはmainで自動実行されなくなった。relayが読むのはmainのts結果という前提。違えば ci-heavy から戻す。
- nishiki-pr-audit は手動実行ではPR差分監査のステップ(`github.event_name == 'pull_request'` 条件)が実行されず、リンカ監査のみ走る。
- usir は public リポで、Actions分数は元々課金対象外。依頼どおり他リポと揃えた。
- 実際の消費分数の削減量は、マージ後の実績を見ないと確定しない(ここでは推定しない)。

## 検証
全YAMLをPyYAMLでパース確認済み。`grep pull_request` 0件。ワークフロー自体の実行検証(Actions上)は未実施。
