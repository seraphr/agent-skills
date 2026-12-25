# review-context.yaml の作成手順

取得済みのPENDINGレビューコメントと、その作成に至るまでのコーディングエージェントとのやり取りをもとに、提出直前の状態を `review-context.yaml` に記録する。

[共通仕様](./common.md)と併用する。

## 作業手順

### 1. 関連する過去のセッションを特定する

利用可能なセッション履歴、トランスクリプト、過去のレビュー結果などを調査し、現在のレビューコメント群の作成に関与したセッションを特定する。

必要に応じて、現在のセッションのコンテキスト圧縮前の履歴や、別のセッション、サブエージェントのレビュー結果も調査する。

以下の情報などを利用して、関連性を判断する。

- 対象リポジトリやPR番号
- レビュー対象のコードやコミット
- 指摘の対象ファイル、関数、クラス
- 指摘された問題の内容
- レビューコメントの内容
- レビューコメントの作成・編集に関するやり取り

現在のレビューと無関係な過去のレビュー作業は対象に含めない。

### 2. 元のレビュー指摘を調べ、記録対象を選ぶ

元のレビュー結果の除外欄も含め、その後の追加指摘やユーザーとのやり取りまで調べる。

エージェントが生成し、自らの判断で除外した指摘は、ユーザーがその指摘を必要と判断したことを確認できる場合に限り記録する。除外欄に掲載されたことや、ユーザーがレビュー全体の提出を依頼したことだけでは、個別の指摘を必要と判断した根拠にはならない。

- エージェントが除外した後、ユーザーが「この指摘も必要です」と述べた場合は、コメントが未登録でも、除外から判断変更までの経緯を記録する。
- ユーザー自身が「この問題は許容する」と判断して投稿を見送った場合も、その判断を記録する。

エージェントが自動的に除外しなかった指摘は、未調査、コメントの登録見送り、他の指摘への統合など、最終的な対応にかかわらず記録する。現在のPENDINGレビューコメントはすべて保存する。

### 3. 各指摘に関する調査・判断・対応を復元する

記録対象の各指摘について、過去のセッションから以下を確認する。

- 当初、何が問題として指摘されたのか
- どのような調査が行われたのか
- 調査の結果、何が判明したのか
- ユーザーまたはエージェントがどのような判断をしたのか
- 判断の理由として何が述べられたのか
- 実際にどのような対応を行ったのか
- どのPENDINGレビューコメントに対応しているのか

複数の調査や追加のやり取りが存在する場合は、最終的な判断に至った経緯が理解できるように記録する。

特に、途中で判断が変更された場合は、その変更と理由を省略しないこと。

## 記録ルール

### 記録の粒度

原則として、独立したレビュー指摘ごとに1レコードを作成する。

同じ指摘について行われた複数回の調査、質問、回答、レビューコメントの編集などは、同一レコードにまとめる。

同じ問題が複数のエージェントによって重複して指摘された場合は、1レコードに統合してよい。

ただし、対象箇所や表面的な問題が類似していても、独立した判断が行われた指摘は別レコードとして維持する。

1つのレビュー指摘から複数のレビューコメントが作られた場合や、複数のレビュー指摘が1つのレビューコメントに統合された場合は、対応するコメントIDによってその関係を表現する。

### レビューコメントの保存

レビューコメント本文は、GitHubから取得した現在の本文をそのまま保存する。

セッション内に存在するコメント案と、GitHubに登録されている現在のコメント本文が異なる場合は、両者を混同しない。

PENDING状態のレビューコメントを、提出済みのコメントとして記録してはならない。

## ファイルフォーマット

### メタデータドキュメント

ファイルの先頭に、以下のフィールドを持つドキュメントを1つ作成する。

| フィールド | 型 | 説明 |
|---|---|---|
| schema_version | integer | 固定値 1 |
| type | string | 固定値 review_context |
| repository | string | owner/repository |
| pull_request_number | integer | 対象PR番号 |
| reviewer | string | レビューを作成したGitHubユーザー名 |
| pending_review_ids | string[] | 対象レビューのID一覧 |
| source_sessions | string[] | 調査した関連セッションの識別子一覧 |
| coverage | enum | セッション・指摘の調査網羅性 |
| coverage_notes | string / null | 網羅性に関する補足 |
| pending_comments | object[] | 取得した全PENDINGレビューコメント |
| unmatched_pending_comment_ids | string[] | 元の指摘を特定できなかったコメントID |

手順2で記録対象外とした指摘は、網羅性の不足に数えず、coverage_notes にも列挙しない。

pending_comments の各要素は以下のフィールドを持つ。

| フィールド | 型 | 説明 |
|---|---|---|
| id | string | レビューコメントID |
| review_id | string | 所属するレビューID |
| path | string / null | 対象ファイル |
| line | integer / null | 現在の対象行 |
| body | string | GitHubから取得したコメント本文 |

元の指摘を特定できなかったコメントも、pending_comments から除外せず、unmatched_pending_comment_ids にIDを記載する。

### レビュー指摘ドキュメント

各レビュー指摘について、以下のフィールドを持つ独立したドキュメントを作成する。

| フィールド | 型 | 説明 |
|---|---|---|
| schema_version | integer | 固定値 1 |
| type | string | 固定値 review_finding |
| id | string | ファイル内で一意のレコードID |
| title | string | 指摘の簡潔なタイトル |
| finding | string | 元のレビュー指摘の内容 |
| investigation | enum | 調査の実施状況 |
| investigation_details | string / null | 調査内容と調査結果 |
| decision | object / null | 確認できた最終的な判断 |
| outcome | enum | 実際の対応結果 |
| action_details | string / null | 実際の対応内容および判断の経緯 |
| pending_comment_ids | string[] | 対応するPENDINGレビューコメントID |
| evidence | object[] | 記録の根拠となる実際の発言 |

id は `finding-001` から始まる連番とする。

可能な限り、元のレビュー指摘が提示された順序でレコードを並べる。

investigation は指摘に対する追加調査の実施状況とする。元のレビュー指摘を発見するためのレビュー作業自体は含めない。

decision は判断が確認できない場合に null とする。actor は共通仕様の全列挙値を使用できる。

#### outcome

以下のいずれかとする。

- pending_comment:
  対応するPENDINGレビューコメントが存在する。
- no_action:
  現時点までに当該指摘への実際の対応を行っていないことを確認できる。
- deferred:
  対応を後回しにすることが明示的に決定された。
- other:
  レビューコメントの登録以外の対応を行った。
- unknown:
  実際にどのような対応を行ったか判断できない。

PENDINGレビューコメントが存在する場合は pending_comment を優先し、その他の対応内容は action_details に記録する。

no_action は、明示的に対応不要と判断したことを意味しない。
意思決定の有無は decision によって区別する。

## 出力例

以下はフォーマットと記録粒度を示すための架空の例である。
この例では、エージェントがいったん除外した「不要なオブジェクト生成」をユーザーが必要と判断した。ほかにエージェントが除外した「変数名の不統一」はユーザーが必要と判断した記録がないため、出力に含めていない。

```yaml
---
schema_version: 1
type: review_context
repository: example/project
pull_request_number: 123
reviewer: example-user
pending_review_ids:
  - "40001"
source_sessions:
  - "session-example-001"
  - "session-example-002"
coverage: complete
coverage_notes: null
pending_comments:
  - id: "50001"
    review_id: "40001"
    path: src/settings.py
    line: 42
    body: |-
      永続化に失敗すると設定を復旧できなくなるため、変更前の設定が維持されるようにしてください。
unmatched_pending_comment_ids: []

---
schema_version: 1
type: review_finding
id: "finding-001"
title: 設定変更失敗時に復旧できなくなる
finding: |-
  設定変更処理の途中で例外が発生すると、設定ファイルが不整合な状態になり、アプリケーションを再起動しても復旧できない。
investigation: performed
investigation_details: |-
  設定の永続化処理と起動時の設定読み込み処理を確認した。
  設定ファイルの書き込み途中で例外が発生した場合に、不完全な設定が残る可能性があることを確認した。
decision:
  actor: user
  conclusion: レビューコメントとして指摘する。
  reason: |-
    一時的なエラーは許容できるが、復旧できなくなる状態は許容できない。
outcome: pending_comment
action_details: |-
  復旧不可能な状態が発生することに焦点を当てたレビューコメントを作成し、PENDINGレビューに登録した。
pending_comment_ids:
  - "50001"
evidence:
  - speaker: user
    session_id: "session-example-002"
    message_ref: null
    quote: |-
      一時的にエラーになるのは問題ありませんが、復旧できなくなるのは困ります。

---
schema_version: 1
type: review_finding
id: "finding-002"
title: 設定の同時変更による競合
finding: |-
  複数のユーザーが同時に設定変更を行うと、一方の変更が失われる可能性がある。
investigation: performed
investigation_details: |-
  設定変更処理に排他制御が存在しないことを確認した。
decision:
  actor: user
  conclusion: レビューコメントとして指摘しない。
  reason: |-
    設定変更の同時実行を想定した運用は行っていない。
outcome: no_action
action_details: null
pending_comment_ids: []
evidence:
  - speaker: user
    session_id: "session-example-002"
    message_ref: null
    quote: |-
      設定変更を複数人が同時に行うような運用は想定していないので、この指摘は不要です。

---
schema_version: 1
type: review_finding
id: "finding-003"
title: 不要なオブジェクト生成
finding: |-
  設定の取得処理において、呼び出しごとに一時オブジェクトが生成されている。
investigation: not_performed
investigation_details: null
decision:
  actor: user
  conclusion: 指摘として残す。
  reason: null
outcome: no_action
action_details: エージェントが除外した後、ユーザーが指摘として残すよう求めた。コメントは未登録。
pending_comment_ids: []
evidence:
  - speaker: user
    session_id: "session-example-002"
    message_ref: null
    quote: |-
      不要なオブジェクト生成の指摘も必要です。
```

## 出力後の確認

ファイル作成後、以下を確認する。

### 網羅性

- 取得したPENDINGレビューコメントをすべて記録したか。
- エージェントが生成して自動的に除外した指摘のうち、ユーザーが必要と判断したことを確認できないものが混入していないか。
- 除外後にユーザーが必要と判断した指摘や、ユーザー自身が投稿を見送った指摘を含め、手順2の記録対象をすべて記録したか。
- セッションや対応関係に不明な部分が残っている場合に、その事実が記録されているか。

### コメントIDの対応関係

- pending_comment_ids のすべてのIDがメタデータの pending_comments に存在するか。
- どの指摘からも参照されていないコメントのIDが unmatched_pending_comment_ids に記録されているか。
