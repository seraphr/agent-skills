"""提出物を観点・候補単位で検証し、採否を毎回原本から再計算する。"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from .checklist import Catalog
from .schema import Mode, Record, fields, read_json, require, text
from .validation import (
    Sources,
    validate_coverage,
    validate_finding,
    validate_verification,
)


@dataclass
class Submission:
    path: Path
    metadata: Record | str | None = None
    rows: dict[str, Record] = field(default_factory=dict)
    invalid: dict[str, list[str]] = field(default_factory=dict)
    error: str = ""

    def problems(self) -> list[str]:
        if self.error:
            return [self.error]
        return [f"{key} {problem}" for key, errors in self.invalid.items() for problem in errors]

    def valid(self) -> dict[str, Record]:
        return {key: row for key, row in self.rows.items() if key not in self.invalid}


@dataclass
class Candidate:
    id: str
    category: str
    finding: Record
    verification: Record | None
    reasons: list[str]

    @property
    def accepted(self) -> bool:
        return not self.reasons


@dataclass
class Review:
    categories: list[str]
    history: dict[str, list[Submission]] = field(default_factory=dict)
    candidates: dict[str, Candidate] = field(default_factory=dict)
    incomplete: list[str] = field(default_factory=list)

    def accepted(self) -> dict[str, Candidate]:
        return {k: v for k, v in self.candidates.items() if v.accepted}


def batch_name(category: str, extra: int | None) -> str:
    if extra is None:
        return category
    require(extra >= 1, "追加候補の番号には正の整数を指定してください")
    return category + (".extra" if extra == 1 else f".extra{extra}")


def reviewer_failures(finding: Record) -> list[Record]:
    return [check for check in finding["checks"] if check["result"] == "FAIL"]


def skipped_verification(finding: Record, submitted: Record | None) -> Record:
    skipped = dict(result="UNKNOWN", reason="観点担当の判定に FAIL があり、再チェックをしなかったため")
    result = dict(
        finding_id=finding["id"],
        classification=skipped,
        checks=[dict(id=c["id"], **skipped) for c in finding["checks"]],
    )
    if submitted and "discovery" in submitted:
        result["discovery"] = submitted["discovery"]
    return result


def assess(
    path: Path,
    category: str,
    catalog: Catalog,
    sources: Sources,
    *,
    extra: int | None = None,
    expected: dict[str, Record] | None = None,
) -> Submission:
    """expected が指定された場合は、担当報告を基に統合検証の提出対象を決める。"""
    report = Submission(path)
    is_review = expected is None
    key, items, meta = (
        ("id", "findings", "coverage") if is_review else ("finding_id", "verifications", "coverage_review")
    )
    try:
        raw = read_json(path)
        fields(raw, ("category", meta, items))
        data = cast(Record, raw)
        require(
            category in catalog.categories and data["category"] == category,
            f"担当観点 {category} と不一致です",
        )
        require(isinstance(data[items], list), f"{items} は配列で提出してください")
        if is_review:
            validate_coverage(data[meta])
        else:
            require(text(data[meta]), "調査範囲の検証根拠 coverage_review が必要です")
        report.metadata = data[meta]
    except ValueError as exc:
        report.error = str(exc)
        return report

    # 担当 FAIL は記録専用。追加調査の発見経緯だけは統合担当が持っている。
    skipped = {fid for fid, finding in (expected or {}).items() if reviewer_failures(finding)}
    prefix = batch_name(category, extra).replace(".", "-")
    for i, row in enumerate(data[items], 1):
        fid = row.get(key) if isinstance(row, dict) else None
        if not text(fid) or not re.fullmatch(prefix + r"-[0-9]+", fid):
            fid = f"invalid-{prefix}-{i}"
            report.invalid[fid] = [f"{items}[{i - 1}] の {key} は {prefix}-001 の形式で指定してください"]
            report.rows[fid] = row if isinstance(row, dict) else {}
            continue
        if fid in report.rows:
            report.invalid.setdefault(fid, []).append("指摘IDの重複")
            continue
        report.rows[fid] = row
        try:
            if expected is None:
                validate_finding(row, category, catalog, sources)
            else:
                require(fid in expected, "正常な担当候補に対応しません")
                validate_verification(
                    row, expected[fid], additional=extra is not None, record_only=fid in skipped
                )
        except ValueError as exc:
            report.invalid[fid] = [str(exc)]
    if expected is not None:
        for fid in expected.keys() - report.rows.keys():
            if fid not in skipped:
                report.invalid[fid] = ["統合検証がありません"]
            elif extra:
                report.invalid[fid] = ["追加調査での発見経緯 discovery が必要です"]
    return report


def submissions(
    directory: Path,
    category: str,
    catalog: Catalog,
    sources: Sources,
    *,
    extra: int | None = None,
    expected: dict[str, Record] | None = None,
) -> list[Submission]:
    """未着・要再提出は処理を止める。再提出済みの不備は呼び出し側で不採用にする。"""
    stem = batch_name(category, extra)
    paths = sorted(path for path in directory.glob(f"{stem}.*.json") if path.stem.rpartition(".")[0] == stem)
    first, second = (directory / f"{stem}.{n}.json" for n in (1, 2))
    require(first in paths, f"{first} の報告がありません。未着・失敗の場合は停止してください")
    require(paths in ([first], [first, second]), f"{stem} の再提出は .2.json の1回までです")
    reports = [assess(p, category, catalog, sources, extra=extra, expected=expected) for p in paths]
    problems = reports[0].problems()
    if len(reports) == 1:
        require(not problems, f"{first} は再提出が必要です\n" + "\n".join(problems))
    else:
        require(problems, f"正常な報告 {first} を再提出で上書きできません")
        # 再提出から消えた候補を監査記録から落とさない。
        if expected is None:
            last = reports[-1]
            for fid, finding in reports[0].rows.items():
                if fid not in last.rows and not fid.startswith("invalid-"):
                    last.rows[fid] = finding
                    last.invalid[fid] = ["再提出した報告から候補が欠落しています"]
    return reports


def rejection_reasons(verification: Record) -> list[str]:
    reasons = []
    classification = verification["classification"]
    if classification["result"] != "PASS":
        reasons.append(f"分類不備（{classification['result']}）{classification['reason']}")
    for row in verification["checks"]:
        if row["result"] != "PASS":
            state = "必要条件の不成立" if row["result"] == "FAIL" else "必要条件の確認不能"
            reasons.append(f"{row['id']} {state}（{row['reason']}）")
    return reasons


def review_batch(
    review: Review,
    directory: Path,
    category: str,
    catalog: Catalog,
    sources: Sources,
    extra: int | None = None,
) -> None:
    label = batch_name(category, extra)
    originals = submissions(directory / "findings", category, catalog, sources, extra=extra)
    report = originals[-1]
    review.history[f"担当 {label}"] = originals
    if report.error:
        verification = None
        failure = report.error
    else:
        results = submissions(
            directory / "verifications", category, catalog, sources, extra=extra, expected=report.valid()
        )
        review.history[f"統合 {label}"] = results
        verification = results[-1]
        failure = verification.error
    if failure and category not in review.incomplete:
        review.incomplete.append(category)

    for fid, row in report.rows.items():
        checks = verification.rows.get(fid) if verification else None
        problems = report.invalid.get(fid)
        if not problems:
            if verification is None or failure:
                problems = [failure]
            else:
                problems = verification.invalid.get(fid)
        failed = reviewer_failures(row) if fid not in report.invalid else []
        if failed:
            checks = skipped_verification(row, checks)
            reasons = [f"{c['id']} 担当判定で不成立（{c['reason']}）" for c in failed]
        elif not problems:
            assert checks is not None
            reasons = rejection_reasons(checks)
        else:
            reasons = []
        if problems:
            reasons.append("報告形式の不備（" + "、".join(problems) + "）")
        require(fid not in review.candidates, f"指摘ID {fid} が重複しています")
        review.candidates[fid] = Candidate(fid, category, row, checks, reasons)


def decide(work: Path, mode: Mode, catalog: Catalog, sources: Sources) -> Review:
    categories = list(catalog.categories)
    if mode == "diff" and not (work / "issue_info.txt").is_file():
        categories.remove("requirements")
    review = Review(categories)
    directory = work / "leader"
    for category in categories:
        review_batch(review, directory, category, catalog, sources)
        # 統合時に別の主張が見つかった場合も、既に検証した追加報告を上書きしない。
        extra_batches = set()
        for path in (directory / "findings").glob(f"{category}.extra*.json"):
            match = re.fullmatch(category + r"\.extra([0-9]*)\.[0-9]+\.json", path.name)
            if match:
                extra_batches.add(int(match[1] or 1))
        for extra in sorted(extra_batches):
            review_batch(review, directory, category, catalog, sources, extra)
    consumed = {s.path for group in review.history.values() for s in group}
    for folder in ("findings", "verifications"):
        for path in (directory / folder).glob("*.json"):
            require(path in consumed, f"対応する提出先のない報告です {path}")
    return review
