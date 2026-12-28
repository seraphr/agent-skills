"""採用候補の照合、統合後の再検証、重要度の対応を確認する。"""

import re
from dataclasses import dataclass
from typing import TypeAlias, cast

from .decision import Review
from .schema import Record, fields, index_rows, require, strings, text
from .validation import CONTENT, Sources, validate_checks, validate_content

PriorityDecision: TypeAlias = tuple[str, str, dict[str, Record]]


@dataclass
class FinalFinding:
    id: str
    category: str
    sources: dict[str, Record]
    content: Record
    omitted: list[Record]
    change: str
    rechecks: list[Record]

    @property
    def failed(self) -> list[str]:
        return [item["id"] for item in self.rechecks if item["result"] != "PASS"]


def covers(location: Record, original: Record) -> bool:
    """同じファイル・変更側の行範囲は、元の範囲を含む形で集約できる。"""
    return bool(
        location["path"] == original["path"]
        and location.get("side", "head") == original.get("side", "head")
        and location["start_line"] <= original["start_line"]
        and location["end_line"] >= original["end_line"]
    )


def merge(review: Review, rows: object, sources: Sources) -> dict[str, FinalFinding]:
    accepted = review.accepted()
    used = set()
    results = {}
    for fid, row in index_rows(rows, "id").items():
        require(re.fullmatch(r"finding-[0-9]+", fid), f"最終指摘ID {fid} が不正です")
        fields(row, ("id", "sources"), ("content", "change", "affected", "rechecks", "omitted"))
        origins = index_rows(row["sources"], "finding_id")
        require(origins, f"{fid} に統合元がありません")
        required: set[str] = set()
        for key, source in origins.items():
            fields(source, ("finding_id", "comparison"))
            require(text(source["comparison"]), f"{fid} に {key} の照合結果がありません")
            require(key in accepted, f"{fid} の統合元 {key} は採用候補ではありません")
            require(key not in used, f"統合元 {key} が重複しています")
            used.add(key)
            required.update(item["id"] for item in accepted[key].finding["checks"])

        primary = accepted[next(iter(origins))]
        omitted = row.get("omitted", [])
        require(isinstance(omitted, list), f"{fid} の omitted は配列です")
        for item in omitted:
            fields(item, ("finding_id", "claim", "reason"))
            require(
                text(item["finding_id"])
                and item["finding_id"] in origins
                and text(item["claim"])
                and text(item["reason"]),
                f"{fid} の除外した主張と出典・理由を確認してください",
            )

        change = row.get("change", "unchanged")
        if change == "unchanged":
            require(
                len(origins) == 1 and "content" not in row and not omitted,
                f"{fid} は統合・編集の種類と内容を指定してください",
            )
            content = {key: primary.finding[key] for key in CONTENT}
        else:
            require(change in ("editorial", "substantive"), f"{fid} の変更種別が不正です")
            fields(row.get("content"), CONTENT)
            content = row["content"]
            validate_content(content, sources)
            for origin in origins:
                for loc in accepted[origin].finding["locations"]:
                    require(
                        any(covers(location, loc) for location in content["locations"]),
                        f"{fid} に {origin} の対象箇所 {loc} がありません",
                    )

        if change == "substantive":
            affected = row.get("affected", [])
            require(
                strings(affected) and len(set(affected)) == len(affected) and set(affected) <= required,
                f"{fid} の変更に関係する適用項目を指定してください。新たな必要条件は追加候補として先に検証してください",
            )
            if content["suggestion"] != primary.finding["suggestion"]:
                require("COM-006" in affected, f"{fid} の修正案の再検証 COM-006 が必要です")
            validate_checks(row.get("rechecks"), affected)
        else:
            require("rechecks" not in row and "affected" not in row, f"{fid} は変更の種類を確認してください")
        results[fid] = FinalFinding(
            fid, primary.category, origins, content, omitted, change, row.get("rechecks", [])
        )
    require(used == accepted.keys(), f"統合先のない採用候補 {sorted(accepted.keys() - used)}")
    return results


def priorities(data: object, final: dict[str, FinalFinding], review: Review) -> PriorityDecision:
    fields(data, ("verdict", "reason", "priorities"))
    data = cast(Record, data)
    require(
        data["verdict"] in ("受入れ可", "要修正", "保留") and text(data["reason"]),
        "受入れ可否と判断理由が必要です",
    )
    expected = [fid for fid, row in final.items() if not row.failed]
    ratings = index_rows(data["priorities"], "finding_id", expected)
    for fid, row in ratings.items():
        fields(row, ("finding_id", "priority", "reason"))
        require(
            text(row["priority"]) and re.fullmatch(r"P[1-8]|FYI", row["priority"]) and text(row["reason"]),
            f"{fid} の重要度または判定理由が不正です",
        )
    if review.incomplete:
        return (
            "保留",
            "報告不備により検証できない観点があります（" + "、".join(review.incomplete) + "）。",
            ratings,
        )
    return data["verdict"], data["reason"], ratings
