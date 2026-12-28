---
name: diff-review
description: 現在のワークスペースのdiffに対して、コードレビューを行います。個別の観点を担当するサブエージェントがこのスキルを読むことは禁止します。またユーザから直接利用することを指定されない限り、レビュー時にこのスキルを利用することは禁止します。 比較対象のコミット・ブランチ・タグ などを指定して（指定していない場合はHEADを指定したものとして）、コミット済み変更・未コミット変更・無視されていない未追跡ファイルを含むdiffに対するコードレビューを実施できます。 `diff-review` スキルを使うことを指示されている場合、このスキルを必ず利用してコードレビューを実施してください。
---

## このスキルを用いて行うこと

サブエージェントを用いて現在のdiffをレビューし、現在のコードが受け入れ可能かどうかを判定し、必要であれば修正すべき点を網羅的に指摘してください。
あなたは統合担当として、観点別の調査と独立検証、指摘の統合、最終成果物の生成を担当します。
本体をコンソールに全文出力し、判定根拠だけを `.agent/temp/review-results/<実行ID>/review.check-result.md` に保存します。

## 重要な注意事項

- `レビューの手順` は `plan tool`（TODOs）を用いて実施してください。
    - この手順は非常に長く、あなたが手順の詳細を忘れてしまう可能性があります。
    - 忘れてしまうのを防ぐため、各項目は、要約せず、サブアイテムを含めて全文をTODOに入れてください。

## 作業ディレクトリ

対象リポジトリで実行します。中間資料は `.agent/temp/review/leader` に保存します。
`$cli` はこのスキルの[共通CLI](./scripts/review/review.py)の絶対パスです。Python 3.11以上が必要です。異常終了時は一時資料を残してください。

## diffを取得するベースコミット

diffを取得するベースコミットは以下の手順で決定します。

- 比較対象のコミット・ブランチ・タグが指定されている場合は、指定された対象とHEADとのマージベースをベースコミットとします。
    - 例えば、比較対象が `feature-branch` の場合は、`git merge-base feature-branch HEAD` の出力がベースコミットとなります。
    - `リモートトラッキングブランチ`との比較が指定された場合は、現在のブランチに設定された upstream（@{upstream}）を比較対象とし、`git merge-base '@{upstream}' HEAD`の出力をベースコミットとします。
    - ベースコミットの取得に失敗した場合や、`リモートトラッキングブランチ`が比較対象とされたにもかかわらず、upstreamが設定されていない場合は動作を停止し、ユーザにエラーを通知してください。
- 指定がない場合は、`HEAD`をベースコミットとします。

## レビューの手順

0. `.agent/temp/review`が存在する場合は動作を停止し、ユーザに一時ディレクトリの削除を促してください。
    - すでに別のレビューが実施中か、以前のレビューの一時ディレクトリが残っている可能性があります。
1. `mkdir -p .agent/temp/review/leader`を実行し、一時ディレクトリを作成してください。
2. レビュー対象の情報を収集して、ファイルに保存してください。
    1. [scripts/output_diff.sh](./scripts/output_diff.sh)を `<skill root>/scripts/output_diff.sh "$base_commit" .agent/temp/review/target.diff` の形式で実行して、レビュー対象のdiffを取得し、ファイルに保存してください。
        - diffの取得に失敗した場合はレビューを停止し、ユーザーにエラーを通知してください。
    2. GitHubのIssueのURLが指定されている場合、[scripts/show_issue.sh](./scripts/show_issue.sh)を実行して、課題の内容を取得し、`.agent/temp/review/issue_info.txt`に保存してください。
3. [共通手順](./references/procedure-manual.md)を `diff` モードで実施してください。[観点別の調査方法](./references/review-points/)、[採用条件](./references/checklists/)、[JSONの報告書式](./references/report-format.md)を用いて、担当報告の保存から重要度判定までを完了してください。
    - `.agent/temp/review/issue_info.txt` がない場合は要件の網羅性を対象外とします。
4. `python3 "$cli" generate-report --mode diff --base "$base_commit"` を実行し、標準出力の全文とリンク先のチェック結果の生成を確認してください。最終回答には標準出力を要約・編集せず全文返してください。
5. 成果物の生成・確認が成功した場合に限り `rm -rf .agent/temp/review` を実行してください。`.agent/temp/` やそのほかの成果物は削除しないでください。

## Available scripts

スキル配下には、以下のスクリプトが用意されています。

### [scripts/show_issue.sh](./scripts/show_issue.sh)

指定された課題の内容を表示するコマンドです。
課題の本文、コメントを全て取得して標準出力に出力します。

実行例:

```bash
<skill root>/scripts/show_issue.sh <issue_url>
```

### [scripts/output_diff.sh](./scripts/output_diff.sh)

現在のワークスペースのdiffを取得して指定されたファイルに出力するコマンドです。
ベースコミットから現在の作業ツリーまでの差分を取得し、コミット済み変更・未コミット変更・無視されていない未追跡ファイルを含みます。

実行例:

```bash
<skill root>/scripts/output_diff.sh <target-commit> <output-path>
```