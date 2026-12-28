"""検証済みの指摘と、形式不備を含む監査記録を別々に出力する。"""

import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from urllib.parse import quote

from .checklist import Catalog
from .decision import Candidate, Review
from .merge import FinalFinding, PriorityDecision
from .schema import Mode, Record, read_json, require, text


def one_line(value: object) -> str:
    return " ".join(value.splitlines()) if text(value) else "記録なし"


def cell(value: object) -> str:
    return one_line(value).replace("|", r"\|")


def block(source: str) -> str:
    length = max([2] + [len(run) for run in re.findall(r"`+", source)]) + 1
    fence = "`" * length
    return f"{fence}\n{source}\n{fence}"


def locations(row: Record) -> str:
    result = []
    for loc in objects(row.get("locations")):
        if text(loc.get("path")) and type(loc.get("start_line")) is int and type(loc.get("end_line")) is int:
            side = "（変更前）" if loc.get("side") == "base" else ""
            start, end = loc["start_line"], loc["end_line"]
            lines = str(start) if start == end else f"{start}-{end}"
            result.append(f"{one_line(loc['path'])}:{lines}{side}")
    return "、".join(result) or "対象箇所を取得できず"


def objects(value: object) -> list[Record]:
    # 再提出後も不備がある行は、読み取れる範囲だけを監査記録に残す。
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def verdict(label: str, item: object) -> list[str]:
    if not isinstance(item, dict):
        return [f"**{label}**　記録なし"]
    reason = item.get("reason")
    parts = [f"**{label}**　{one_line(item.get('result'))}", reason if text(reason) else "記録なし"]
    refs = item.get("references")
    if isinstance(refs, list) and refs:
        parts.append("参照先　" + "、".join(map(one_line, refs)))
    extra = item.get("additional_investigation")
    if isinstance(extra, dict):
        parts.extend(["**追加調査**　" + one_line(extra.get("question")), one_line(extra.get("result"))])
    return parts


def candidate_details(item: Candidate, catalog: Catalog) -> list[str]:
    row = item.finding
    verification = item.verification or {}
    point = catalog.categories[item.category]
    sub = row.get("subcategory")
    name = point.name
    if text(sub):
        name += " / " + point.subcategories.get(sub, one_line(sub))
    parts = [
        f'<a id="{item.id}"></a>',
        f"#### {item.id}　{one_line(row.get('title'))}",
        "**統合前の採否**　" + ("採用" if item.accepted else "不採用"),
        f"**観点**　{name}",
        "**対象箇所**　" + locations(row),
        "**元の主張**　" + one_line(row.get("summary")),
        "**詳細**　" + one_line(row.get("description")),
        "**修正案**　" + one_line(row.get("suggestion")),
    ]
    if "discovery" in verification:
        parts.append("**統合担当による発見経緯**　" + one_line(verification["discovery"]))
    if item.reasons:
        parts.append("**不採用理由**\n\n" + "\n".join(f"- {one_line(s)}" for s in item.reasons))
    parts.extend(verdict("分類", verification.get("classification")))

    def by_id(data: Record) -> dict[str, Record]:
        return {r["id"]: r for r in objects(data.get("checks")) if text(r.get("id"))}

    original, verified = by_id(row), by_id(verification)
    try:
        keys = catalog.required(item.category, sub)
    except ValueError:
        keys = ()
    table = ["| ID | 必要条件 | 担当 | 統合 |", "|---|---|---|---|"]
    details = []
    for key in dict.fromkeys((*keys, *original, *verified)):
        condition = catalog.checks[key].condition if key in catalog.checks else "未定義"
        a, b = original.get(key), verified.get(key)
        left = cell(a.get("result")) if a else "—"
        right = cell(b.get("result")) if b else "—"
        table.append(f"| {cell(key)} | {cell(condition)} | {left} | {right} |")
        details.extend([f"##### {one_line(key)}　{condition}", *verdict("担当", a), *verdict("統合", b)])
    return [*parts, "\n".join(table), *details]


def history_details(review: Review) -> list[str]:
    def areas(label: str, values: list[str]) -> str:
        if not values:
            return label + "　なし"
        return label + "\n\n" + "\n".join("- " + one_line(value) for value in values)

    parts = ["## 観点別の調査範囲"]
    errors = ["## 報告形式の不備・再提出"]
    for name, attempts in review.history.items():
        latest = attempts[-1]
        parts.append("### " + name)
        meta = latest.metadata
        if latest.error:
            parts.append("報告不備により検証できず")
        elif isinstance(meta, dict):
            parts.extend(
                [
                    areas("確認済み", meta["checked_areas"]),
                    "選定理由　" + meta["rationale"],
                    areas("未確認", meta["unchecked_areas"]),
                    "網羅性の確信度　" + meta["confidence"],
                ]
            )
        else:
            assert meta is not None
            parts.append(meta)
        if len(attempts) == 1:
            continue
        errors.append("### " + name)
        for i, attempt in enumerate(attempts, 1):
            errors.append(f"**{i}回目**　{attempt.path.name}")
            errors.extend(attempt.problems() or ["不備解消"])
            if i == 1:
                for fid, row in attempt.rows.items():
                    if row == latest.rows.get(fid):
                        continue
                    errors.append("#### 再提出前の判定　" + fid)
                    if "classification" in row:
                        errors.extend(verdict("分類", row["classification"]))
                    for check in objects(row.get("checks")):
                        errors.extend(verdict(one_line(check.get("id")), check))
    return parts + errors + (["なし"] if len(errors) == 1 else [])


def body_finding(
    number: int, finding: FinalFinding, rating: Record, review: Review, catalog: Catalog, link: str
) -> list[str]:
    row = finding.content
    authors = []
    size = len(finding.rechecks)
    for key in finding.sources:
        item = review.candidates[key]
        name = catalog.categories[item.category].name
        authors.append(
            f"統合担当（{name}の追加調査）"
            if item.verification and "discovery" in item.verification
            else name + "担当"
        )
        size += len(item.finding["checks"])
    count = "延べ" if len(finding.sources) > 1 or finding.rechecks else "全"
    return [
        f"### {number}. [{rating['priority']}] {row['title']}",
        "**発見者**　" + "・".join(dict.fromkeys(authors)),
        f"**採用条件**　[{count}{size}項目を確認済み]({link}#{finding.id})",
        "**重要度の理由**　" + rating["reason"],
        "#### 対象ソースコード",
        locations(row),
        *map(block, row["excerpts"]),
        "#### 概要",
        row["summary"],
        "#### 詳細",
        row["description"],
        "#### 修正案",
        row["suggestion"],
    ]


def render(
    target: str,
    link: str,
    catalog: Catalog,
    review: Review,
    final: dict[str, FinalFinding],
    decision: PriorityDecision,
) -> tuple[str, str]:
    status, reason, ratings = decision
    intro = [f"**対象**　{target}", f"**受入れ判断**　{status}", reason]
    body = ["# レビュー結果", *intro, f"[チェック結果]({link})"]
    rejected = [item for item in review.candidates.values() if not item.accepted]
    failed = [f for f in final.values() if f.failed]
    audit = [
        "# レビューチェック結果",
        "## レビュー対象",
        *intro,
        "## 検証結果のサマリー",
        f"採用 {len(ratings)}件、候補の不採用 {len(rejected)}件、統合後の不採用 {len(failed)}件、"
        f"検証できない観点 {len(review.incomplete)}件",
        *history_details(review),
        "## 採用された指摘",
    ]
    comparison = ["| 最終ID | 元のID | 変更 | 根拠の照合 |", "|---|---|---|---|"]
    changes = {"unchanged": "原文", "editorial": "整理", "substantive": "実質変更"}
    published: dict[str, list[FinalFinding]] = {category: [] for category in review.categories}
    aggregated: dict[str, list[FinalFinding]] = {category: [] for category in review.categories}
    for f in final.values():
        if f.failed:
            continue
        published[f.category].append(f)
        for category in {review.candidates[key].category for key in f.sources} - {f.category}:
            aggregated[category].append(f)
    ordered = [f for group in published.values() for f in group]
    numbers = {f.id: i for i, f in enumerate(ordered, 1)}

    for category in review.categories:
        body.append("## " + catalog.categories[category].name)
        if category in review.incomplete:
            body.append("報告不備により検証できず")
        elif not published[category] and not aggregated[category]:
            body.append("指摘なし")
        for f in aggregated[category]:
            name = catalog.categories[f.category].name
            body.append(f"「{name}」の[指摘 {numbers[f.id]}]({link}#{f.id})に統合　{f.content['title']}")
        for f in published[category]:
            body.extend(body_finding(numbers[f.id], f, ratings[f.id], review, catalog, link))

    def details(f: FinalFinding) -> list[str]:
        parts = [
            f'<a id="{f.id}"></a>',
            f"### {f.id}　{f.content['title']}",
            "**対象箇所**　" + locations(f.content),
            f.content["summary"],
            "**最終修正案**　" + f.content["suggestion"],
        ]
        if f.failed:
            parts.append("**最終判定**　不採用（再検証で未通過　" + "、".join(f.failed) + "）")
        else:
            rating = ratings[f.id]
            parts.append(f"**最終判定**　採用 [{rating['priority']}]　{rating['reason']}")
        for key, source in f.sources.items():
            comparison.append(
                f"| [{f.id}](#{f.id}) | [{key}](#{key}) | {changes[f.change]} | "
                f"{cell(source['comparison'])} |"
            )
            parts.extend(candidate_details(review.candidates[key], catalog))
        for item in f.omitted:
            parts.append(f"**除外した主張**　{item['finding_id']}　{item['claim']}\n\n理由　{item['reason']}")
        for check in f.rechecks:
            key = check["id"]
            parts.append(f"#### 統合後の再検証　{key}　{catalog.checks[key].condition}")
            parts.extend(verdict("再判定", check))
        return parts

    for f in ordered:
        audit.extend(details(f))
    if not ratings:
        audit.append("なし")
    for collection in (body, audit):
        collection.append("## 検証の結果取り除かれた指摘")
        if not rejected and not failed:
            collection.append("なし")
    removed = [(item.id, item.finding) for item in rejected] + [(f.id, f.content) for f in failed]
    for fid, row in removed:
        body.extend(
            [
                "### " + one_line(row.get("title")),
                "対象箇所　" + locations(row),
                "概要　" + one_line(row.get("summary")),
                f"[検証結果と不採用理由]({link}#{fid})",
            ]
        )
    for item in rejected:
        audit.extend(["### 不採用　" + item.id, *candidate_details(item, catalog)])
    for f in failed:
        audit.extend(details(f))
    audit.extend(["## 指摘の統合・照合結果", "\n".join(comparison) if final else "なし"])
    return "\n\n".join(body) + "\n", "\n\n".join(audit) + "\n"


def write_reports(files: dict[Path, str]) -> None:
    """全原稿を書き出せた時点で、ファイルごとに既存の成果物を置き換える。"""
    staged = {}
    try:
        for path, content in files.items():
            require(not path.is_dir(), f"成果物の出力先がディレクトリです {path}")
            with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
                staged[path] = Path(tmp.name)
                tmp.write(content)
        for path, source in staged.items():
            source.replace(path)
    finally:
        for source in staged.values():
            source.unlink(missing_ok=True)


def generate(
    work: Path,
    mode: Mode,
    base: str | None,
    catalog: Catalog,
    review: Review,
    final: dict[str, FinalFinding],
    decision: PriorityDecision,
) -> str:
    if mode == "pr":
        info = read_json(work / "pr_info.json")
        if not (
            isinstance(info, dict)
            and type(info.get("number")) is int
            and text(branch := info.get("headRefName"))
        ):
            raise ValueError("pr_info.json に number と headRefName が必要です")
        stem = f"review_{info['number']}_{branch.replace('/', '-')}"
        target = f"PR #{info['number']}　{branch}　{info.get('url', '')}".rstrip()
        check_path = Path(stem + ".check-result.md")
        link = "./" + quote(check_path.name)
    else:
        require(text(base), "diff には --base でベースコミットを指定してください")
        target = f"{base} から作業ツリーまで"
        parent = work.parent / "review-results"
        parent.mkdir(parents=True, exist_ok=True)
        prefix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
        check_path = Path(mkdtemp(prefix=prefix, dir=parent)) / "review.check-result.md"
        link = quote(str(check_path.absolute()))
    body, audit = render(target, link, catalog, review, final, decision)
    if mode == "pr":
        body_path = Path(stem + ".md")
        write_reports({check_path: audit, body_path: body})
        return f"{body_path}\n{check_path}\n"
    write_reports({check_path: audit})
    return body
