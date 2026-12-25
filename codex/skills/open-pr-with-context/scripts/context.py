# /// script
# requires-python = ">=3.10"
# dependencies = ["PyYAML>=6"]
# ///
"""GitHub REST APIの取得結果から収集範囲と投稿案を作る。通信・投稿は行わない。"""

import argparse
import hashlib
import json
import re
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

import yaml

START = "<!-- review-response-context-index:start -->"
END = "<!-- review-response-context-index:end -->"
ENTRY = "<!-- review-response-context "
PART = "<!-- review-response-context-id: "
LIMIT = 65536
NAME = "review-response-context.yaml"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def timestamp(value):
    check(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value),
          "日時はUTCのISO 8601形式で指定してください")
    return datetime.fromisoformat(value[:-1])


def compact(data):
    return json.dumps(data, separators=(",", ":"))


def index(entries, url):
    lines = [START, "## レビュー対応の記録", "",
             "| 回 | 収集期間（UTC） | 件数 | 網羅性 | 記録 |", "|---|---|---:|---|---|"]
    for e in entries:
        label = e["collection_id"]
        if "supplement_of" in e:
            label += f'（{e["supplement_of"]} の補足）'
        links = " ".join(f"[{NAME} ({n})]({url}#issuecomment-{cid})"
                         for n, cid in enumerate(e["comment_ids"], 1))
        lines.append(f'| {label} | {e["from"]} ～ {e["through"]} | '
                     f'{e["record_count"]} | {e["coverage"]} | {links} |')
    lines.append("")
    lines.extend(ENTRY + compact(e) + " -->" for e in entries)
    return "\n".join([*lines, END])


def history(pr):
    body = (pr["body"] or "").replace("\r\n", "\n")
    prefix, marker, rest = body.partition(START)
    if not marker:
        check(END not in body and ENTRY not in body and "review-response-context-index" not in body,
              "管理情報の開始位置が不明です")
        return body, []
    entries = [json.loads(line[len(ENTRY):-4]) for line in rest.splitlines() if line.startswith(ENTRY)]
    check(entries and body.count(START) == body.count(END) == 1
          and ENTRY not in prefix and marker + rest.rstrip() == index(entries, pr["html_url"]),
          "管理情報と一覧が一致しません。元コメントを照合してください")
    return prefix, entries


def plan(pr, entries):
    start = pr["created_at"]
    seen = set()
    periods = {}
    for i, e in enumerate(entries, 1):
        cid = f"review-response-{i:03d}"
        ids = e["comment_ids"]
        check(e["version"] == 1 and e["collection_id"] == cid
              and e["coverage"] in ("complete", "partial") and e["record_count"] >= 0
              and re.fullmatch("(?:[0-9a-f]{40}|[0-9a-f]{64})", e["head_sha"])
              and re.fullmatch("[0-9a-f]{64}", e["sha256"])
              and ids and all(re.fullmatch("[0-9]+", n) for n in ids)
              and len(set(ids)) == len(ids) and not seen.intersection(ids),
              "収集履歴の識別子またはメタデータが不正です")
        seen.update(ids)
        if "supplement_of" in e:
            check(periods.get(e["supplement_of"]) == (e["from"], e["through"]), "補足の対象が不正です")
        else:
            check(e["from"] == start and timestamp(start) <= timestamp(e["through"]), "収集期間が不連続です")
            periods[cid] = (start, e["through"])
            start = e["through"]
    return dict(collection_id=f"review-response-{len(entries)+1:03d}",
                **{"from": start}, include_from=not entries, head_sha=pr["head"]["sha"])


def split(text, info, limit=LIMIT):
    """区切りの改行はデータ外に置き、分割した原文をそのまま連結できるようにする。"""
    fence = "`" * max([3] + [len(s) + 1 for s in re.findall(r"`{3,}", text)])

    def wrap(data, n, total):
        header = PART + compact(dict(info, part=n, total=total)) + " -->"
        return (f"{header}\n\n<details>\n<summary>{NAME} ({n}/{total})</summary>\n\n"
                f"{fence}yaml\n{data}\n{fence}\n\n</details>")

    if len(wrap(text, 1, 1)) <= limit:
        return [wrap(text, 1, 1)]
    capacity = limit - len(wrap("", 999999, 999999))
    check(capacity > 0, "コメントの囲みが長すぎます")
    boundaries = [m.start() for m in re.finditer(r"(?m)^---$", text)] + [len(text)]
    chunks = []
    start = 0
    while start < len(text):
        stop = start + capacity
        boundary = boundaries[bisect_right(boundaries, stop) - 1]
        end = boundary if boundary > start else stop
        chunks.append(text[start:end])
        start = end
    check(len(chunks) <= 999999, "分割数が多すぎます")
    return [wrap(data, i, len(chunks)) for i, data in enumerate(chunks, 1)]


def read_header(body):
    line = body.split("\n", 1)[0]
    check(line.startswith(PART) and line.endswith(" -->"), "コメントの管理情報が不正です")
    return json.loads(line[len(PART):-4])


def restore(comments, collection_id, login):
    chunks = {}
    info = None
    for c in comments:
        body = c["body"].replace("\r\n", "\n")
        if not body.startswith(PART):
            continue
        header = read_header(body)
        if header["collection_id"] != collection_id:
            continue
        n = header.pop("part")
        check(c["user"]["login"] == login and n not in chunks and 1 <= n <= header["total"]
              and (info is None or info == header), "投稿者、分割番号または管理情報が一致しません")
        info = header
        match = re.search(r"\n(`{3,})yaml\n(.*)\n\1\n\n</details>\Z", body, re.S)
        check(match, "コメントの形式が不正です")
        chunks[n] = match[2]
    check(info and len(chunks) == info["total"], "全分割が揃っていません")
    text = "".join(chunks[i] for i in sorted(chunks))
    check(hashlib.sha256(text.encode()).hexdigest() == info["sha256"], "復元した内容が一致しません")
    return text


def build(pr, comments, text, output, supplement=None):
    prefix, entries = history(pr)
    next_run = plan(pr, entries)
    meta, *rows = yaml.safe_load_all(text)
    check(text.startswith("---\n") and meta["schema_version"] == 1
          and meta["type"] == "review_response_context"
          and meta["repository"] == pr["base"]["repo"]["full_name"]
          and meta["pull_request_number"] == pr["number"]
          and meta["collection_id"] == next_run["collection_id"], "PR、収集IDまたは形式が一致しません")
    check(meta["coverage"] in ("complete", "partial")
          and (meta["coverage"] == "complete" or meta["coverage_notes"]), "網羅性の記録が不正です")
    for i, row in enumerate(rows, 1):
        check(row["schema_version"] == 1 and row["type"] == "review_response_finding"
              and row["id"] == f"finding-{i:03d}" and row["decision"]["actor"] == "user",
              f"指摘 {i} の形式または判断者が不正です")
    info = dict(version=1, **{k: meta[k] for k in ("collection_id", "from", "through", "head_sha", "coverage")},
                record_count=len(rows), sha256=hashlib.sha256(text.encode()).hexdigest())
    if supplement:
        info["supplement_of"] = supplement
    else:
        check(meta["from"] == next_run["from"], "収集開始日時が一致しません")
    parts = split(text, info)
    ids = [None] * len(parts)
    known = {}
    for entry in entries:
        previous = entry.copy()
        previous_ids = previous.pop("comment_ids")
        for n, cid in enumerate(previous_ids, 1):
            known[cid] = dict(previous, part=n, total=len(previous_ids))
    for c in comments:
        body = c["body"].replace("\r\n", "\n")
        cid = str(c["id"])
        if cid in known:
            check(read_header(body) == known.pop(cid), "過去の投稿と管理情報が一致しません")
            continue
        if not body.startswith(PART):
            continue
        header = read_header(body)
        n = header["part"] - 1
        check(c["user"]["login"] == meta["author"] and 0 <= n < len(parts)
              and ids[n] is None and body == parts[n], "未登録の投稿が一致しません。再投稿せず照合してください")
        ids[n] = cid
    check(not known, "管理情報が参照する過去のコメントを取得できません")
    # 旧HEADでの投稿を完了済みの場合だけ、その回の本文リンクを復旧できる。
    check(meta["head_sha"] == next_run["head_sha"] or all(ids), "HEADが変わりました。収集範囲を再確認してください")
    if all(ids):
        check(restore(comments, meta["collection_id"], meta["author"]) == text, "原文と一致しません")
    # 投稿前にも本文の長さと履歴の整合性を検証する。
    provisional = [cid or str(10**19 + n) for n, cid in enumerate(ids)]
    updated = entries + [dict(info, comment_ids=provisional)]
    plan(pr, updated)
    separator = "" if entries or not prefix else "\n\n"
    body = prefix + separator + index(updated, pr["html_url"])
    check(len(body) <= LIMIT, "PR本文が長すぎます。既存本文を維持して中断してください")
    output.mkdir()
    for n, (cid, part) in enumerate(zip(ids, parts), 1):
        if not cid:
            (output / f"comment-{n:06d}.md").write_text(part, encoding="utf-8")
    target = "body.md" if all(ids) else "preview.md"
    (output / target).write_text(body, encoding="utf-8")
    return dict(comment_ids=ids, body=target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", type=Path, help="PRのJSON。単独指定で次回の範囲を表示")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore", nargs=4, metavar=("COMMENTS", "ID", "LOGIN", "OUTPUT"),
                      help="コメントから指定回のYAMLを新規ファイルに復元")
    mode.add_argument("--build", nargs=3, type=Path, metavar=("YAML", "COMMENTS", "OUTPUT"),
                        help="YAML、通常コメントのJSON配列、新規出力ディレクトリ")
    parser.add_argument("--supplement-of", help="補足対象の収集ID")
    args = parser.parse_args()
    try:
        pr = json.loads(args.pr.read_text(encoding="utf-8"))
        if args.restore:
            comments, cid, login, output = args.restore
            text = restore(json.loads(Path(comments).read_text(encoding="utf-8")), cid, login)
            with open(output, "x", encoding="utf-8") as stream:
                stream.write(text)
            return
        if args.build:
            source, comments, output = args.build
            result = build(pr, json.loads(comments.read_text(encoding="utf-8")),
                           source.read_text(encoding="utf-8"), output, args.supplement_of)
        else:
            result = plan(pr, history(pr)[1])
        print(compact(result))
    except (ValueError, TypeError, KeyError, IndexError, OSError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
