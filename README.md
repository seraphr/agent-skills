# agent-skills
privateなリポジトリから、共有可能なskillsをコピーしてきたリポジトリ

## 注意

ここにあるskillsは、Codex CLIを対象に調整されています。
他のコーディングエージェントでは意図通り動かないかもしれません。
調整した時期はものによって異なりますが、GPT-6.0〜GPT-6.3-Astra あたりです。

一部のスキルは、resources ディレクトリにあるファイルをシンボリックリンクで参照しています。
実際に利用する場合は`cp -L`などで、シンボリックリンクを解決してコピーしてください。

----

## エージェント

Codex用エージェント定義のみが置いてあります。

### レビュー用

#### [codex/agents/focused-reviewer.toml](codex/agents/focused-reviewer.toml)

レビュー系スキルから起動される想定の、観点ごとのレビューエージェントです。
弱いモデルを利用し、指摘の候補を列挙することを目的としています。

と言いつつ、gpt-6世代のころに計測した結果、luna だと時間が伸びて微妙だったので、最近は強めのモデルを使っています。

#### [codex/agents/lead-reviewer.toml](codex/agents/lead-reviewer.toml)

レビュー系スキルで利用する想定の、レビュー統括エージェントです。
強いモデルを利用し、`focused-reviewer`が出してきた指摘候補を検証し、最終的なレビュー結果に残すべきものをフィルタすることを目的としています。

### 実装用

#### [codex/agents/luna-developer.toml](codex/agents/luna-developer.toml)

弱いモデル（gpt-6-luna-xhigh）を利用し、個別具体的なコーディングを行うためのエージェントです。
`implement-prepared-issue`スキルから利用されることを想定して定義してあります。

----

## スキル

### コードレビュー

これらのスキルは複数のサブエージェントを起動します。
デフォルトのサブエージェント設定だと、起動可能なエージェント数が足らず、非常に長い時間がかかる場合があります。

```toml
[agents]
max_concurrent_threads_per_session = 13
```

**ワークフロー**

私が行っている、これらのスキルを利用した主なワークフローは以下の通りです。

- レビューをする場合
    - `$run-pr-review`を実施
    - すべての指摘ごとに以下を行う
        1. `$describe-review <指摘>`で、指摘を理解する
        2. 追加で質問したりして、コメントを作るかどうか、作るとしたらどのようなコメントにするかを決める
        3. `～という方針で、指摘をPRコメントにしてください`のようなプロンプトでPRコメントを作成
    - `$submit-pending-review-with-context`で、指摘を選んだ経緯を添えて保留中のレビューを提出（[開発ワークフロー](#開発ワークフロー)を参照）
    - レビューへの対応が行われたら `$check-review-response <review url>`で対応結果を確認
- レビュー結果に対応する場合（自己レビュー）
    - `$run-pr-review`を実施
    - すべての指摘ごとに以下を行う
        1. `$describe-review <指摘>`で、指摘を理解する
        2. 追加で質問したりして、修正するべきかどうか、修正するとしたらどのような方針にするかを決める
        3. plan モードを用いて計画を作成して実行
        4. コミットを作成
            - https://github.com/openai/symphony/blob/main/.codex/skills/commit/SKILL.md を少し調整したものを使っているが、本リポジトリには入れていない
- レビュー結果に対応する場合（他者レビュー）
    - すべての指摘ごとに以下を行う
        1. `$describe-review <指摘URL>`で、指摘を理解する
        2. 追加で質問したりして、修正するべきかどうか、修正するとしたらどのような方針にするかを決める
        3. plan モードを用いて計画を作成して実行
        4. コミットを作成
            - https://github.com/openai/symphony/blob/main/.codex/skills/commit/SKILL.md を少し調整したものを使っているが、本リポジトリには入れていない


#### [codex/skills/pr-review](codex/skills/pr-review)

最終調整時期: GPT-6.2

現在のワークスペースにチェックアウトされているブランチに対応するGitHubのプルリクエストに対して、コードレビューを行います。

- ghコマンドが利用可能である必要があります
    - 対象PRの特定、関連課題の特定、PRのdiff取得に利用します
- 複数観点ごとに、サブエージェントを起動してレビューを行うため、トークンの消費量が結構大きいので注意してください
- [`lead-reviewer.toml`](codex/agents/lead-reviewer.toml) / [`focused-reviewer.toml`](codex/agents/focused-reviewer.toml)で定義されるサブエージェントを利用することを想定しています
    - 利用しなくても動作するようにSKILL.mdは書いていますが、調整などはしていません
    - 以下のような役割分担をする想定です
        - 弱いモデルを使った`focused-reviewer`によって、観点ごとにレビューを行う
        - 強いモデルを使った`lead-reviewer`によって観点ごとのレビュー結果を検証し、レビュー結果を生成する
- `run-pr-review`スキルを経由して実行されることを想定しています。

#### [codex/skills/run-pr-review](codex/skills/run-pr-review)

最終調整時期: GPT-6.2

- `pr-review`を実行するためのメタスキルです
- 新規にレビューの統括サブエージェントを起動して、そのサブエージェントに`pr-review`を利用させます。

#### [codex/skills/diff-review](codex/skills/diff-review)

最終調整時期: GPT-6.2

現在のワークスペースのdiffに対して、コードレビューを行います。
基本的な動作は、`pr-review`スキルと同様ですが、レビュー対象がプルリクエストのdiffではなく、指定した比較対象ベースコミットとのdiffになります。

比較対象には、コミット・ブランチ・タグを指定可能で、指定していなかった場合HEADが指定されたものとして取り扱います。

GitHubの課題を与えると、それを要件として、要件の充足をチェックします。

`implement-prepared-issue`スキルから参照されています。


#### [codex/skills/describe-review](codex/skills/describe-review)

最終調整時期: GPT-6.2

レビュー指摘に対して解説を行います。
解説に加えて以下を行います。

- 指摘の妥当性・修正の案の評価
- 問題への既存の言及があればその解説
- 別の修正案の提示
- 類似の問題の探索

`$describe-review <指摘URL>` / `$describe-review <指摘文字列>`などで利用できます。
対象の指摘を指摘しなかった場合、`run-pr-review`スキルが生成するファイルを読みに行きます。

#### [codex/skills/gen-pr-comment](codex/skills/gen-pr-comment)

指摘を元に、PRのレビューコメントをpending状態で作成します。

```
以下の指摘をPRコメントにしてください。

---

<指摘>
```

などのプロンプトで利用できます。


### 開発ワークフロー

GitHub CLI（`gh`）を利用できる環境で、GitHub Issue に実装に必要な決定事項をまとめ、Issue の URL を渡して実装を依頼します。
実装後は Draft PR を作り、セルフレビューを済ませてから他の人にレビューを依頼します。

```mermaid
flowchart TD
    prepare["Issue に仕様・設計と判断理由を記録<br/>prepare-issue-for-implementation"]
    prepare -->|未決事項がある| prepare
    prepare -->|実装に必要な情報が揃った| impl["実装・検証・コミット・差分レビュー<br/>implement-prepared-issue"]
    impl --> draft["Draft PR を作成<br/>draft-pr-with-context"]
    draft --> self["作成者がセルフレビュー<br/>run-pr-review"]
    self -->|修正が必要| fix["修正・検証・コミット・push"]
    fix --> self
    self -->|修正なし| ready["レビュー対応と必須 CI を確認し、Draft を解除<br/>open-pr-with-context"]
    ready --> request["作成者がレビューを依頼"]
    request --> review["レビュアーが初回レビューまたは対応を確認<br/>run-pr-review / check-review-response"]
    review -->|指摘あり| pending["コメントを保留状態で作成<br/>gen-pr-comment"]
    pending --> submit["レビュアーがレビューを提出<br/>submit-pending-review-with-context"]
    submit -->|差し戻し| respond["PR を Draft に戻す<br/>作成者が必要な修正を push し、指摘に返信"]
    respond --> self
    review -->|指摘なし| approve["承認"]
    approve --> merge["マージ"]
```

#### [codex/skills/prepare-issue-for-implementation](codex/skills/prepare-issue-for-implementation)

最終調整時期: GPT-6.3-Astra

`$prepare-issue-for-implementation <IssueのURL>` で、ユースケース、要件、仕様、設計、検証方針などを対話しながら決めます。
選択肢や採用理由も含めて Issue にコメントとして残します。

ひととおり決めたらコンテキストをクリアし、同じ Issue に対してこのスキルを再実行します。
それまでの会話を知らないエージェントが、Issue の本文とコメントだけで実装に着手できるかを確認するためです。

#### [codex/skills/prepare-issue-for-goal](codex/skills/prepare-issue-for-goal)（Deprecated）

最終調整時期: GPT-6.1（ただし、diffが１万行以下程度の規模にしか、まだ使えていない）

移行先は [prepare-issue-for-implementation](codex/skills/prepare-issue-for-implementation) です。
準備が済んだら、`/goal` を使わずに次のスキルを直接呼び出せます。

#### [codex/skills/implement-prepared-issue](codex/skills/implement-prepared-issue)

最終調整時期: GPT-6.3-Astra

Codex の `persistent` モードで使うことを想定しています。

`$implement-prepared-issue <IssueのURL>` で、Issue の本文とコメントに基づいて実装・検証し、変更のまとまりごとにコミットします。
中断した場合も同じコマンドで再開できます。コミット履歴、未コミットの変更、保存済みのレビュー結果を確認して、続きから作業します。

PR を作る前に、内部で `diff-review` を実行し、修正が必要な指摘がなくなるまで修正・検証・再レビューを繰り返します。
レビューは再開前の分も含めて最大5回です。5回目にも修正が必要な場合は、修正と検証を済ませ、再レビューで完了を確認できていないことを報告して停止します。
レビューを繰り返すため、実行時間とトークン消費量が大きくなることがあります。

#### PR に判断の経緯を残す（`*-with-context`）

最終調整時期: GPT-6.3-Astra（以下の3スキル共通）

「なぜこの仕様を選んだのか」「エージェントの指摘を調べたうえで、なぜコメントしなかったのか」といった経緯は、最終的な差分やレビューコメントだけでは分かりません。
そこで、関連するセッション履歴や GitHub 上のやり取りから、判断とその理由を主題ごとに YAML にまとめ、PR 上に残します。
後から複数の PR を横断して調べ、個人やプロジェクトが暗黙に持っている判断基準を言語化し、チームで共有するための資料にします。

| 誰が、いつ使うか | スキル | 記録する内容と場所 |
| --- | --- | --- |
| 作成者が実装後に Draft PR を作るとき | [`$draft-pr-with-context <IssueのURL>`](codex/skills/draft-pr-with-context) | 仕様策定時の選択と理由、エージェントの実装に対して作成者が加えた修正を `prepare-context.yaml` として PR 本文の末尾に添えます。 |
| 作成者がセルフレビューや他者の指摘に対応し、Draft を解除するとき | [`$open-pr-with-context`](codex/skills/open-pr-with-context) | 指摘に対してどう対応するかを決めた経緯を `review-response-context.yaml` として PR コメントに投稿し、PR 本文の末尾にリンクを追加します。 |
| レビュアーが保留中のレビューを提出するとき | [`$submit-pending-review-with-context`](codex/skills/submit-pending-review-with-context) | 指摘ごとの調査内容や、コメントするかどうかを決めた経緯を `review-context.yaml` としてレビュー本文に添えます。 |

作成者側の2つのスキルでは、作成者自身の判断を記録します。エージェントだけで決めたことや、履歴から確認できない理由は作成者の判断として記録しません。

レビューの提出種別は、指定しなければ `COMMENT` です。変更を要求する場合は `REQUEST_CHANGES` を指定します。
差し戻す場合は、レビューの提出とは別に PR を Draft に戻します。
作成者は指摘への対応と返信を済ませ、セルフレビューの後にもう一度 `$open-pr-with-context` を実行します。
前回の記録以降に行った判断は、Draft に戻す前のものも含めて記録されます。

**投稿前の注意**　判断の根拠となる発言が原文のまま GitHub に掲載されることがあります。
3つのスキルとも、public・internal リポジトリでは投稿前に明示的な承認を求め、private リポジトリでは確認を省略します。
記録の形式や対象は [開発中の判断を記録する共通仕様と各 YAML の作成手順](resources/development-context) を参照してください。
