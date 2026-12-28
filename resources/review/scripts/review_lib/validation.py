"""個々の指摘と検証報告を検査する。判定根拠の意味は統合担当が確認する。"""

import codecs
import re
from collections.abc import Collection
from pathlib import Path

from .checklist import Catalog
from .schema import Record, collect_rows, fields, index_rows, require, strings, text

CONTENT = ("title", "locations", "excerpts", "summary", "description", "suggestion")


class Sources:
    """作業ツリーの行数と、変更前・削除済みファイルの差分上の行範囲を照合する。"""

    def __init__(self, work: Path) -> None:
        self.lines: dict[Path, int] = {}
        self.ranges: dict[tuple[str, str | None], list[tuple[int, int]]] = {}
        for name in ("pr.diff", "target.diff"):
            path = work / name
            if path.is_file():
                self._read_ranges(path)

    def _read_ranges(self, path: Path) -> None:
        old = new = None
        with path.open(encoding="utf-8", errors="replace") as diff:
            for line in diff:
                if line.startswith("diff --git "):
                    old = new = None
                elif line.startswith("--- ") and not new:
                    old = self._filename(line[4:])
                elif line.startswith("+++ ") and not new:
                    new = self._filename(line[4:])
                elif match := re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line):
                    for side, name, start, count in (
                        ("base", old, match[1], match[2]),
                        ("head", new, match[3], match[4]),
                    ):
                        first = int(start)
                        self.ranges.setdefault((side, name), []).append((first, first + int(count or 1) - 1))

    @staticmethod
    def _filename(header: str) -> str:
        name = header.rstrip("\r\n").split("\t")[0]
        if name.startswith('"') and name.endswith('"'):
            # core.quotePath の設定により、生のUTF-8と8進表記のどちらもあり得る。
            name = codecs.escape_decode(name[1:-1].encode("utf-8"))[0].decode("utf-8", "replace")
        return name[2:] if name.startswith(("a/", "b/")) else name

    def check(self, location: Record) -> None:
        fields(location, ("path", "start_line", "end_line"), ("side",))
        name, side = location["path"], location.get("side", "head")
        require(
            text(name) and "\x00" not in name and "\n" not in name and "\r" not in name, "対象パスが不正です"
        )
        path = Path(name)
        require(
            not path.is_absolute() and ".." not in path.parts and side in ("base", "head"),
            f"{name} のパスまたは side が不正です",
        )
        start, end = location["start_line"], location["end_line"]
        require(type(start) is int and type(end) is int and 0 < start <= end, f"{name} の行範囲が不正です")
        if any(lo <= start <= end <= hi for lo, hi in self.ranges.get((side, name), [])):
            return
        try:
            if side == "head" and path.resolve().is_relative_to(Path.cwd()) and path.is_file():
                if path not in self.lines:
                    with path.open("rb") as src:
                        self.lines[path] = sum(1 for _ in src)
                if end <= self.lines[path]:
                    return
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"対象箇所を読み取れません {name}（{exc}）") from exc
        raise ValueError(f"対象箇所が見つかりません {side} {name}:{start}-{end}")


def validate_content(row: Record, sources: Sources) -> None:
    for key in ("title", "summary", "description", "suggestion"):
        require(text(row[key]), f"{key} が空または文字列以外です")
    require(len(row["title"].splitlines()) == 1, "title は1行にしてください")
    require(strings(row["excerpts"]), "excerpts にコードの抜粋が必要です")
    require(isinstance(row["locations"], list) and row["locations"], "locations に対象箇所が必要です")
    for loc in row["locations"]:
        sources.check(loc)


def validate_verdict(
    row: Record, *, classification: bool = False, original: str | None = None, reviewer: bool = False
) -> None:
    required = ["result", "reason"]
    if not classification:
        required.append("id")
    optional = ["references"]
    if not reviewer:
        optional.append("additional_investigation")
    fields(row, required, optional)
    require(row["result"] in ("PASS", "FAIL", "UNKNOWN"), "判定値が不正です")
    require(text(row["reason"]), "判定根拠 reason が必要です")
    require(strings(row.get("references", []), empty=True), "references は参照先の文字列配列です")
    if not reviewer and ("UNKNOWN" in (original, row["result"]) or "additional_investigation" in row):
        detail = row.get("additional_investigation")
        if not isinstance(detail, dict):
            raise ValueError("追加調査 additional_investigation が必要です")
        fields(detail, ("question", "result"))
        require(text(detail["question"]) and text(detail["result"]), "追加調査の論点と結果が必要です")


def validate_checks(
    rows: object,
    required: Collection[str],
    *,
    originals: dict[str, Record] | None = None,
    reviewer: bool = False,
) -> None:
    checks, errors = collect_rows(rows, "id", required)
    for key, check in checks.items():
        if key not in required:
            continue
        try:
            original = originals[key]["result"] if originals is not None else None
            validate_verdict(check, reviewer=reviewer, original=original)
        except ValueError as exc:
            errors.append(f"{key} {exc}")
    require(not errors, "、".join(errors))


def validate_coverage(coverage: Record) -> None:
    fields(coverage, ("checked_areas", "rationale", "unchecked_areas", "confidence"))
    require(strings(coverage["checked_areas"]), "checked_areas に調査範囲が必要です")
    require(text(coverage["rationale"]), "rationale に調査範囲の根拠が必要です")
    require(strings(coverage["unchecked_areas"], empty=True), "unchecked_areas は文字列配列です")
    require(coverage["confidence"] in ("high", "medium", "low"), "confidence が不正です")


def validate_finding(row: Record, category: str, catalog: Catalog, sources: Sources) -> None:
    fields(row, ("id", *CONTENT, "checks"), ("subcategory",))
    required = catalog.required(category, row.get("subcategory"))
    validate_content(row, sources)
    validate_checks(row["checks"], required, reviewer=True)


def validate_verification(
    row: Record, finding: Record, *, additional: bool, record_only: bool = False
) -> None:
    required = ["finding_id"]
    if additional:
        required.append("discovery")
    if not record_only:
        required.extend(("classification", "checks"))
    fields(row, required)
    if additional:
        require(text(row["discovery"]), "追加調査での発見経緯 discovery が必要です")
    if record_only:
        return
    validate_verdict(row["classification"], classification=True)
    originals = index_rows(finding["checks"], "id")
    validate_checks(row["checks"], originals, originals=originals)
