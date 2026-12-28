---
name: pr-review
description: 現在のワークスペースにチェックアウトされているブランチに対応するgithubのプルリクエストに対して、コードレビューを行います。 個別の観点を担当するサブエージェントがこのスキルを読むことは禁止します。 またユーザから直接利用することを指定されない限り、レビュー時にこのスキルを利用することは禁止します。
---

## このスキルを用いて行うこと

貴方は、プルリクエストの受入れ担当者として、サブエージェントを用いてgithub のプルリクエストをレビューし、プルリクエストが受入れ可能であるかどうかを判定し、必要であれば修正すべき点を網羅的に指摘してください。
あなたは統合担当として、観点別の調査と独立検証、指摘の統合、最終成果物の生成を担当します。
本体を `review_${プルリクエストID}_${ブランチ名}.md`、判定根拠を同名の `*.check-result.md` に出力します。

## 重要な注意事項

- `レビューの手順` は `plan tool`（TODOs）を用いて実施してください。
    - この手順は非常に長く、あなたが手順の詳細を忘れてしまう可能性があります。
    - 忘れてしまうのを防ぐため、各項目は、要約せず、サブアイテムを含めて全文をTODOに入れてください。

## 作業ディレクトリ

対象リポジトリで実行します。中間資料は `.agent/temp/review/leader` に保存します。
`$cli` はこのスキルの[共通CLI](./scripts/review/review.py)の絶対パスです。Python 3.11以上が必要です。異常終了時は一時資料を残してください。

## レビューの手順

0. `.agent/temp/review`が存在する場合は動作を停止し、ユーザに一時ディレクトリの削除を促してください。
    - すでに別のレビューが実施中か、以前のレビューの一時ディレクトリが残っている可能性があります。
1. `mkdir -p .agent/temp/review/leader`を実行し、一時ディレクトリを作成してください。
2. プルリクエストの ID を特定し、プルリクエストの情報を取得してください
    - [scripts/fetch_repo_info.sh](./scripts/fetch_repo_info.sh)を実行し、`.agent/temp/review/repo_info.json`に保存してください
    - `.agent/temp/review/repo_info.json`から`owner` `repo` `pullRequestNumber`を読み取ってください
3. プルリクエストの diff や 関連課題の情報など、レビューに必要な情報を取得してください
    - [scripts/fetch_pr_info.sh](./scripts/fetch_pr_info.sh)で`.agent/temp/review/pr_info.json`を作成してください
    - [scripts/fetch_pr_diff.sh](./scripts/fetch_pr_diff.sh)で`.agent/temp/review/pr.diff`を作成してください
    - [scripts/fetch_changed_files.sh](./scripts/fetch_changed_files.sh)で`.agent/temp/review/changed_files.json`を作成してください
    - [scripts/fetch_related_issues.sh](./scripts/fetch_related_issues.sh)で、関連 issue の本文と全コメントを含む`.agent/temp/review/related_issues.json`を作成してください
    - 取得した内容は`.agent/temp/review/`以下の一時ファイルとして保存してください
4. [共通手順](./references/procedure-manual.md)を `pr` モードで実施してください。[観点別の調査方法](./references/review-points/)、[採用条件](./references/checklists/)、[JSONの報告書式](./references/report-format.md)を用いて、担当報告の保存から重要度判定までを完了してください。
5. `python3 "$cli" generate-report --mode pr` を実行し、表示された2ファイルを確認してください。ブランチ名の `/` は `-` になります。受入れ判断と両方のパスを報告してください。
6. 成果物の生成・確認が成功した場合に限り `rm -rf .agent/temp/review` を実行してください。`.agent/temp/` やそのほかの成果物は削除しないでください。

## 収集コマンド

### [scripts/fetch_repo_info.sh](./scripts/fetch_repo_info.sh)

現在のワークスペースから、`owner`、`repo`、`nameWithOwner`、`pullRequestNumber`を取得するコマンドです。

実行例:

```bash
scripts/fetch_repo_info.sh .agent/temp/review/repo_info.json
```
#### `repo_info.json` の構造

[scripts/fetch_repo_info.sh](./scripts/fetch_repo_info.sh) が出力する `.agent/temp/review/repo_info.json` は、GitHub API のレスポンスをそのまま保存したものではありません。
以下のトップレベルキーを持つフラットな JSON です。

```json
{
  "owner": "kurusugawa-computer",
  "repo": "sensoriz-packages",
  "nameWithOwner": "kurusugawa-computer/sensoriz-packages",
  "pullRequestNumber": 182
}
```


### [scripts/fetch_pr_info.sh](./scripts/fetch_pr_info.sh)

対象プルリクエストの本文、base/head ブランチ、変更件数、ラベル、関連 issue 参照などのメタデータを取得するコマンドです。

実行例:

```bash
repo_info_json=.agent/temp/review/repo_info.json
owner=$(jq -r '.owner' "$repo_info_json")
repo=$(jq -r '.repo' "$repo_info_json")
pull_request_number=$(jq -r '.pullRequestNumber' "$repo_info_json")
scripts/fetch_pr_info.sh "$owner" "$repo" "$pull_request_number" .agent/temp/review/pr_info.json
```

### [scripts/fetch_pr_diff.sh](./scripts/fetch_pr_diff.sh)

対象プルリクエストそのものの diff を取得するコマンドです。デフォルトブランチとの差分は取得しません。

実行例:

```bash
repo_info_json=.agent/temp/review/repo_info.json
owner=$(jq -r '.owner' "$repo_info_json")
repo=$(jq -r '.repo' "$repo_info_json")
pull_request_number=$(jq -r '.pullRequestNumber' "$repo_info_json")
scripts/fetch_pr_diff.sh "$owner" "$repo" "$pull_request_number" .agent/temp/review/pr.diff
```

### [scripts/fetch_changed_files.sh](./scripts/fetch_changed_files.sh)

対象プルリクエストで変更されたファイル一覧を取得するコマンドです。

実行例:

```bash
repo_info_json=.agent/temp/review/repo_info.json
owner=$(jq -r '.owner' "$repo_info_json")
repo=$(jq -r '.repo' "$repo_info_json")
pull_request_number=$(jq -r '.pullRequestNumber' "$repo_info_json")
scripts/fetch_changed_files.sh "$owner" "$repo" "$pull_request_number" .agent/temp/review/changed_files.json
```

### [scripts/fetch_related_issues.sh](./scripts/fetch_related_issues.sh)

対象プルリクエストの`closingIssuesReferences`を起点に、関連 issue の本文と全コメントを含む詳細を JSON 配列で取得するコマンドです。関連 issue が無ければ空配列を出力します。出力は LLM が読む一次情報であり、人間向けの整形ファイルは作成しません。

実行例:

```bash
repo_info_json=.agent/temp/review/repo_info.json
owner=$(jq -r '.owner' "$repo_info_json")
repo=$(jq -r '.repo' "$repo_info_json")
pull_request_number=$(jq -r '.pullRequestNumber' "$repo_info_json")
scripts/fetch_related_issues.sh "$owner" "$repo" "$pull_request_number" .agent/temp/review/related_issues.json
```
