"""TOMLを読み込み、採用条件の定義と参照を検証し、適用項目を確定する。"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .schema import Record, fields, index_rows, require, strings, text


@dataclass(frozen=True)
class Check:
    id: str
    condition: str
    evidence: str


@dataclass(frozen=True)
class Category:
    name: str
    file: str
    subcategories: dict[str, str]
    applicable: dict[str | None, tuple[str, ...]]


@dataclass(frozen=True)
class Catalog:
    categories: dict[str, Category]
    checks: dict[str, Check]

    def required(self, category: str, subcategory: str | None = None) -> tuple[str, ...]:
        require(text(category) and category in self.categories, f"未定義の観点 {category}")
        point = self.categories[category]
        if point.subcategories:
            require(
                text(subcategory) and subcategory in point.subcategories,
                f"{category} のサブ観点には {list(point.subcategories)} の指定が必要です",
            )
        else:
            require(subcategory is None, f"{category} にサブ観点はありません")
        return point.applicable[subcategory]


def load_catalog(references: Path) -> Catalog:
    docs = {}
    for path in sorted((references / "checklists").glob("*.toml")):
        try:
            docs[path.stem] = tomllib.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"{path.name} を読み取れません（{exc}）") from exc
    points = {p.stem for p in (references / "review-points").glob("*.md")}
    mismatch = (points | {"common"}) ^ docs.keys()
    require(points and not mismatch, f"観点ファイルと定義が対応していません {sorted(mismatch)}")
    return build_catalog(docs)


def build_catalog(docs: dict[str, Record]) -> Catalog:
    checks: dict[str, Check] = {}
    categories: dict[str, Category] = {}

    def group(data: Record, *, top: bool = False) -> tuple[str, ...]:
        fields(data, ("id", "name"), ("checks", "subcategories") if top else ("checks", "include"))
        require(
            text(data["id"]) and re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", data["id"]),
            f"識別子が不正です {data['id']}",
        )
        require(text(data["name"]), f"{data['id']} の名称が空です")
        ids = data.get("include", [])
        require(strings(ids, empty=True), f"{data['id']} の include が不正です")
        local = index_rows(data.get("checks", []), "id")
        for key, row in local.items():
            fields(row, ("id", "condition", "evidence"))
            require(re.fullmatch(r"[A-Z][A-Z0-9-]*-[0-9]+", key), f"{key} が不正なチェックIDです")
            require(key not in checks, f"{key} の定義が重複しています")
            require(text(row["condition"]) and text(row["evidence"]), f"{key} の条件・根拠が空です")
            checks[key] = Check(**row)
        require(ids or local, f"{data['id']} のチェック項目がありません")
        return tuple(ids) + tuple(local)

    require("common" in docs, "common の定義がありません")
    common = group(docs["common"], top=True)
    require(
        docs["common"]["id"] == "common" and "subcategories" not in docs["common"],
        "共通定義のIDまたは階層が不正です",
    )
    for stem, doc in docs.items():
        if stem == "common":
            continue
        try:
            base = common + group(doc, top=True)
            key = doc["id"]
            require(
                key not in categories and key not in ("common", "finding"),
                f"観点ID {key} が重複または予約されています",
            )
            subs = index_rows(doc.get("subcategories", []), "id")
            applicable: dict[str | None, tuple[str, ...]] = {
                sid: base + group(sub) for sid, sub in subs.items()
            }
            categories[key] = Category(
                doc["name"], stem, {s: sub["name"] for s, sub in subs.items()}, applicable or {None: base}
            )
        except ValueError as exc:
            raise ValueError(f"{stem}（{exc}）") from exc

    # 後のファイルで定義した項目も参照できるよう全定義の収集後に解決する。
    for key, point in categories.items():
        for sub, ids in point.applicable.items():
            require(len(set(ids)) == len(ids), f"{key}/{sub} で適用項目が重複しています")
            missing = set(ids) - checks.keys()
            require(not missing, f"{key}/{sub} の未定義参照 {sorted(missing)}")
    return Catalog(categories, checks)
