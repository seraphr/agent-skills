"""定義と中間報告に共通する入力検証。"""

import json
import re
from collections.abc import Collection
from pathlib import Path
from typing import Any, Literal, TypeAlias, TypeGuard, cast

# 入力レコードの各フィールドは、用途ごとの検証で型を確定する。
Record: TypeAlias = dict[str, Any]
JsonValue: TypeAlias = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
Mode: TypeAlias = Literal["pr", "diff"]


def require(ok: object, message: str) -> None:
    if not ok:
        raise ValueError(message)


def fields(value: object, required: Collection[str], optional: Collection[str] = ()) -> None:
    require(isinstance(value, dict), "オブジェクトが必要です")
    value = cast(Record, value)
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    problems = []
    if missing:
        problems.append(f"必須項目がありません {sorted(missing)}")
    if extra:
        problems.append(f"未定義の項目です {sorted(extra)}")
    require(not problems, "、".join(problems))


def text(value: object) -> TypeGuard[str]:
    # json.loads は対応するペアがないサロゲートも復号する。UTF-8出力前に当該行で検出する。
    return isinstance(value, str) and bool(value.strip()) and not re.search(r"[\ud800-\udfff]", value)


def strings(values: object, *, empty: bool = False) -> TypeGuard[list[str]]:
    return isinstance(values, list) and (empty or bool(values)) and all(map(text, values))


def collect_rows(
    rows: object, key: str, expected: Collection[str] | None = None
) -> tuple[dict[str, Record], list[str]]:
    """正しく識別できた行を返し、IDの不備と行の内容を一度に検査できるようにする。"""
    require(isinstance(rows, list), "配列が必要です")
    rows = cast(list[object], rows)
    result = {}
    errors = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not text(row.get(key)):
            errors.append(f"[{i}] {key} が不正です")
        elif row[key] in result:
            errors.append(f"{row[key]} が重複しています")
        else:
            result[row[key]] = row
    if expected is not None:
        if missing := set(expected) - result.keys():
            errors.append(f"不足 {sorted(missing)}")
        if extra := result.keys() - set(expected):
            errors.append(f"対象外 {sorted(extra)}")
    return result, errors


def index_rows(rows: object, key: str, expected: Collection[str] | None = None) -> dict[str, Record]:
    result, errors = collect_rows(rows, key, expected)
    require(not errors, "、".join(errors))
    return result


def unique_object(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSONキー {key!r} が重複しています")
        result[key] = value
    return result


def read_json(path: Path) -> JsonValue:
    try:
        return cast(JsonValue, json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object))
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path.name} を読み取れません（{exc}）") from exc
