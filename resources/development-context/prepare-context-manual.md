# prepare-context.yaml の作成手順

[共通仕様](./common.md)と併用し、対象Issueの作成からPR作成直前までにユーザーが行った判断を記録する。

## 1. 判断の経緯を復元する

1. 対象Issueの本文と全ページのコメントから、目的、要件、設計、判断理由、却下・保留・対象外の事項を洗い出す。コメントのURLを控える。取得できないページがあれば不足を記録する。
2. リポジトリ、IssueのURL・番号・題名、特徴的な文言、ブランチ、コミット、変更箇所を照合し、Issue作成・仕様策定・実装・修正に関わったセッションを探す。Issue番号の採番前の会話や現在のセッションの圧縮前の履歴も調べる。無関係なセッションは含めない。
3. Issueコメントが最新の決定だけに書き直されている場合がある。会話中の質問、選択肢、回答、方針変更と理由を時系列で照合する。エージェントによる要約をユーザーの原文として引用しない。
4. エージェントの実装完了時点をセッション中のコミットや作業記録から特定し、その後のコミットとPR対象の最終差分を調べる。未コミットで実装が終わっていた場合は当時の編集記録も照合する。修正前後の状態、誰が修正を指示・実施したか、理由を確認する。

## 2. ユーザーが判断した主題を選ぶ

- ユーザーが提示した要件・制約、個別の選択・指示・承認・却下、保留、対象外とする判断、判断の変更を含める。実装後の本人の修正と、本人の指示でエージェントが行った修正は区別して記録する。
- 反論がなかったこと、Issueコメント案の一括承認、「この仕様で実装して」という依頼だけでは個別の判断とみなさない。本人のアカウントで投稿されたIssueやコミットでも、投稿者名・著者名だけで本人の判断や編集とは断定しない。
- エージェントだけで決めた事項は除外する。ユーザーの判断を理解するために必要な提案や調査結果だけを背景として残す。
- 修正者や理由を特定するための追加質問はしない。本人の判断も修正も確認できない差分は除外する。本人の修正を確認できれば、理由や発言がなくても変更の事実を記録する。意図を推測しない。
- 独立した主題ごとに1件とし、最初の判断順に並べる。同じ主題についての再検討や実装後の変更はまとめ、最終判断を decision に、途中の判断・理由と変更前後の状態を action_details に残す。

## 3. ファイルフォーマット

以下の順序で全フィールドを出力する。共通フィールドの型・意味は共通仕様に従う。

### メタデータ（先頭に1件）

| フィールド | 型 | 内容 |
|---|---|---|
| schema_version | integer | 1 |
| type | string | prepare_context |
| repository | string | PR作成先 |
| issue_url | string | 対象IssueのURL |
| author | string | PRを作成するGitHubユーザー名 |
| source_sessions | string[] | 調査した関連セッションの識別子 |
| coverage | enum | complete / partial |
| coverage_notes | string / null | 調査範囲や不足の補足 |

履歴の欠落、実装完了時点や修正者を特定できないなど、対象範囲の網羅性が不明なら `partial` とし、不足を coverage_notes に残す。
エージェントだけの判断を除外したことや、理由が述べられなかったこと自体は不足に数えない。
0件の場合も調査範囲と結果を coverage_notes に記録する。十分に調査できた場合は0件でも `complete` とする。

### 意思決定（0件以上）

| フィールド | 型 | 内容 |
|---|---|---|
| schema_version | integer | 1 |
| type | string | prepare_decision |
| id | string | `decision-001` からの連番 |
| title | string | 主題の簡潔なタイトル |
| phase | enum | この主題でユーザーが最初に判断した段階 |
| topic | string | 判断に至った背景・論点 |
| alternatives | string[] | 実際に検討された選択肢。確認できなければ [] |
| investigation | enum | この論点に関する当時の調査状況 |
| investigation_details | string / null | 当時の調査内容と結果 |
| decision | object | 必須。actor は user のみ。理由が不明なら reason は null |
| outcome | enum | PR作成時点での対応結果 |
| action_details | string / null | 判断の変遷や実際の対応内容 |
| references | string[] | 根拠となるIssue、コメント、コミット等のURL |
| evidence | object[] | 重要な発言の原文。発言がない修正では [] とし、根拠を references と action_details に残す |

phase は仕様策定・設計時の `preparation`、実装中の `implementation`、エージェントの実装完了後からPR作成までの `post_implementation` から選ぶ。

outcome は次のいずれかとする。

- `implemented` — 判断が実装に反映された。
- `not_implemented` — 実装しないことを決めた。差分にないことだけでは選ばない。
- `deferred` — 対応や判断を保留した。
- `other` — その他の対応を行った。内容を action_details に記録する。
- `unknown` — 実際の対応結果を確認できない。

## 出力例

以下は架空の例である。2件目はユーザーが自分で修正したことだけを伝え、理由を述べなかった場合を示す。

```yaml
---
schema_version: 1
type: prepare_context
repository: example/project
issue_url: https://github.com/example/project/issues/123
author: example-user
source_sessions:
  - "session-example-001"
  - "session-example-002"
coverage: complete
coverage_notes: null

---
schema_version: 1
type: prepare_decision
id: "decision-001"
title: 設定変更の反映タイミング
phase: preparation
topic: 設定変更をいつ反映するか。
alternatives:
  - 即時に反映する
  - 再起動時に反映する
investigation: performed
investigation_details: 既存の設定はすべて起動時に読み込んでいた。
decision:
  actor: user
  conclusion: 再起動時に反映する。
  reason: 設定変更時は必ず再起動する運用のため。
outcome: implemented
action_details: 既存の起動時の読み込み処理に設定項目を追加した。
references:
  - https://github.com/example/project/issues/123#issuecomment-10001
evidence:
  - speaker: user
    session_id: "session-example-001"
    message_ref: null
    quote: |-
      設定変更時は必ず再起動する運用です。
      再起動時に反映してください。

---
schema_version: 1
type: prepare_decision
id: "decision-002"
title: 設定値の検証処理を分ける
phase: post_implementation
topic: エージェントは2項目の検証処理を共通関数にまとめていた。
alternatives: []
investigation: unknown
investigation_details: null
decision:
  actor: user
  conclusion: 各項目で個別に検証する。
  reason: null
outcome: implemented
action_details: 実装完了後にユーザーが共通関数を削除し、各項目に検証処理を移した。
references:
  - https://github.com/example/project/commit/1234567890abcdef
evidence:
  - speaker: user
    session_id: "session-example-002"
    message_ref: null
    quote: 検証処理は私の方で項目ごとに分けました。
```

## 出力後の確認

- 各レコードにユーザーの個別判断または本人による修正の裏付けがあり、decision.actor が user になっているか。
- 却下や保留、判断の変更、実装完了後の修正を見落としていないか。修正の指示者と実施者を混同していないか。
- phase は最初の判断、decision は最終判断、outcome は実際の対応結果に一致しているか。
- references と evidence は該当する主題の根拠に対応し、発言元のセッションは source_sessions に含まれているか。
- 記録が0件の場合も、調査範囲と結果、不足の有無をメタデータから判断できるか。
