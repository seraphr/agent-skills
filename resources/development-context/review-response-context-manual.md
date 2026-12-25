# review-response-context.yaml の作成手順

[共通仕様](./common.md)と併用する。PR作成者としてレビューに対応するユーザー自身の判断を、独立した指摘ごとに記録する。Open化のために今回行った検査や指摘の再評価は、当時の調査に含めない。

## 1. 元の指摘と判断の経緯を復元する

- PR、ブランチ、対象コミット、ファイル、指摘の文言、レビュー・コメントIDから関連セッションを特定する。圧縮前の会話、サブエージェントのレビュー結果、除外した指摘、その後の追加調査も調べる。GitHubのレビュー・スレッド・PRコメントと、コミット履歴や差分を照合する。
- 収集期間を判定する基準は**本人が判断した日時**。初回はPR作成日時以降、それ以降は前回の通常収集終了日時より後から、今回の終了日時までを含める。Ready期間の判断も拾う。期間外の指摘、判断、自動修正は今回の判断に必要な背景に限る。発言日時と、後から行われた編集・コミット・投稿の日時を区別する。
- 同一の判断をセッションとGitHubの両方で発見しても1回だけ記録する。指摘ID、スレッド、発言位置、差分などを照合し、同じ指摘に対する新たな方針変更は今回の判断として残す。境界付近で判断が重複しそうな場合は該当する過去の記録だけを照合する。判断時期や本人の関与を特定できない場合は推測せず、不足を記録する。
- 以前の `partial` を自動で再調査しない。明示的に補足を依頼された場合だけ対象回と既存の補足を照合し、新たに判明した情報を別の収集IDで記録する。元の通常回と同じ `from`、`through` にして `--build` に `--supplement-of review-response-001` のように対象回を指定する。本文とコメントの管理情報に `supplement_of` が入り、通常収集の開始位置は進まない。通常回とは別に検証・投稿する。

## 2. 記録対象を選ぶ

- 本人による調査・修正指示、提案の選択、修正不要の判断、保留、回答、手作業による変更、以前の方針の変更を含める。エージェントが関与せずGitHubだけで完結した対応も対象とする。
- 今回の続行確認で、特定の指摘について本人が対応見送りなどを決めた場合も含める。単なるOpen化・投稿・CI待ちの省略の許可から個別の指摘の承認を推定しない。
- 対象が明確な「全部直して」は対象の各指摘に対する判断として残す。指示の対象を確認し、個別の修正方法や理由まで本人が決めたとみなさない。単に対応を委任しただけで、個別判断も明確な一括指示もなければ除外する。
- レビュアーの指摘だけ、エージェントだけの自動修正・見送り、無反応、本人の関与を確認できない変更は除外する。Gitの著者名やGitHubのアカウントだけで本人の操作と断定しない。修正者や理由を補う追加質問はしない。
- 自動対応の後に本人が変更を指示・実施した場合は、元の指摘、自動対応の内容と当時の理由、本人が問題にした点、変更指示とその理由、実施者と最終的な差分を区別して残す。本人の判断が自動対応の一部に限られるときは範囲を明示する。
- 同じ指摘への複数の調査や再検討はまとめ、独立した判断は分ける。最終判断を `decision` に、途中の判断と実際の対応を `action_details` に残す。

## 3. ファイルフォーマット

以下の順に全フィールドを出力する。共通の型と定義は共通仕様に従う。日時はUTCのISO 8601形式で引用符を付け、末尾を `Z` とする。改行はLFとする。

### メタデータ（先頭に1件）

| フィールド | 型 | 内容 |
|---|---|---|
| schema_version | integer | 1 |
| type | string | review_response_context |
| repository | string | ベースリポジトリ |
| pull_request_number | integer | PR番号 |
| author | string | 対応するユーザーのGitHubログイン名 |
| collection_id | string | PR内で一意の収集ID。review-response-001 からの連番 |
| from | string | 収集開始日時 |
| through | string | 収集終了日時 |
| head_sha | string | 収集時のPR HEADの完全なSHA |
| source_sessions | string[] | 調査した関連セッションの識別子 |
| coverage | enum | complete / partial |
| coverage_notes | string / null | 不足範囲や理由、必要な補足 |

履歴の欠落などで網羅性を確認できなければ `partial` とする。理由が述べられなかったこと、エージェントだけの対応の除外自体は不足に数えない。0件でもメタデータを作り、調査範囲と結果を coverage_notes に記録する。十分に調査できた場合は0件でも `complete` にできる。

### レビュー対応（0件以上）

| フィールド | 型 | 内容 |
|---|---|---|
| schema_version | integer | 1 |
| type | string | review_response_finding |
| id | string | ファイル内で finding-001 からの連番 |
| title | string | 指摘の概要 |
| origin | enum | セルフレビューは self_review、他者レビューは external_review、同一問題を双方が指摘した場合は both |
| finding | string | 元の指摘内容 |
| investigation | enum | 当時の追加調査の実施状況 |
| investigation_details | string / null | 調査内容と結果 |
| decision | object | 必須。actor は user のみ。本人の判断理由が不明なら reason は null |
| decision_scope | enum | 個別判断は individual、対象が明確な一括指示は batch。一括指示後の個別判断は individual |
| outcome | enum | 実際の対応結果 |
| automated_action | object / null | 本人の判断に先行した自動対応。該当しなければ null |
| action_details | string / null | 判断の変遷と最終的な対応内容 |
| review_thread_ids | string[] | 関連するGitHubレビュースレッドID。該当しなければ [] |
| references | string[] | 指摘、返信、コミット、必要に応じて過去の記録へのURL |
| evidence | object[] | 根拠となる発言原文。GitHubの発言は session_id を null、message_ref を発言URLにする |

outcome は修正済みなら `fixed`、修正しない判断は `no_change`、回答で完了した場合は `answered`、保留は `deferred`、判断後に未対応と確認できれば `no_action`、その他は `other`、対応結果が不明なら `unknown` とする。

automated_action は `details`（実際の自動対応、string）、`reason`（当時エージェントが説明した理由、string / null）、`references`（関連コミット等のURL、string[]）を順に持つ。複数の自動対応があれば対応と理由の関係を崩さず時系列で記す。

## 出力例

以下は架空の例である。

```yaml
---
schema_version: 1
type: review_response_context
repository: example/project
pull_request_number: 123
author: example-user
collection_id: "review-response-001"
from: "2026-12-01T01:00:00Z"
through: "2026-12-03T08:00:00Z"
head_sha: "1234567890abcdef1234567890abcdef12345678"
source_sessions:
  - "session-example-001"
coverage: complete
coverage_notes: null

---
schema_version: 1
type: review_response_finding
id: "finding-001"
title: 検証処理の共通化を取りやめる
origin: self_review
finding: 2項目で検証処理が重複している。
investigation: performed
investigation_details: 両方の設定項目の検証条件と利用箇所を調べた。
decision:
  actor: user
  conclusion: 各項目で個別に検証する。
  reason: 要件が異なり、将来は別々に変更する可能性がある。
decision_scope: individual
outcome: fixed
automated_action:
  details: エージェントが検証処理を共通関数に抽出した。
  reason: 重複を解消するため。
  references:
    - https://github.com/example/project/commit/abcdef012345
action_details: 自動修正後に本人が共通化の取りやめを指示し、エージェントが検証処理を各項目に戻した。
review_thread_ids: []
references:
  - https://github.com/example/project/commit/abcdef123456
evidence:
  - speaker: user
    session_id: "session-example-001"
    message_ref: null
    quote: |-
      この2つは別の要件から来ています。
      将来的に別々に変更する可能性があるので、共通化しないでください。

---
schema_version: 1
type: review_response_finding
id: "finding-002"
title: 設定変更の即時反映を見送る
origin: external_review
finding: 再起動せずに新しい設定を反映できないか。
investigation: unknown
investigation_details: null
decision:
  actor: user
  conclusion: 即時反映は実装しない。
  reason: 設定変更時には必ず再起動する運用のため。
decision_scope: individual
outcome: no_change
automated_action: null
action_details: ユーザーが運用を説明し、対応しない旨をスレッドに返信した。
review_thread_ids:
  - "PRRT_example001"
references:
  - https://github.com/example/project/pull/123#discussion_r10001
  - https://github.com/example/project/pull/123#discussion_r10002
evidence:
  - speaker: user
    session_id: null
    message_ref: "https://github.com/example/project/pull/123#discussion_r10002"
    quote: 設定変更時は必ず再起動する運用なので、今回は即時反映には対応しません。
```

## 出力後の確認

- 各レコードに対象期間内の本人の判断を示す根拠があるか。過去の判断の再掲や、他者・エージェントだけの判断が混入していないか。
- セルフレビューと他者レビューの両方、GitHub上だけの対応、一括指示、見送り、方針変更を確認したか。
- 自動対応と本人の判断の内容・理由を分離し、指示と実際の対応結果を区別したか。
- 発言元、スレッドID、コメント・コミットのURLが正しい主題を指すか。取得できたセッションIDが source_sessions に含まれているか。
- 収集ID、期間、HEAD、記録件数、網羅性が管理情報と一致するか。
