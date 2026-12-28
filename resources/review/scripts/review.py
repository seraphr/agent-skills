#!/usr/bin/env python3
"""レビューの提出物を検証し、指摘の採否を確定してMarkdownを生成する。"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# install.sh はリンクを展開する。配布先では両スキル自身の references を参照する。
SCRIPTS = Path(__file__).resolve().parent
REFERENCES = SCRIPTS.parent.parent / "references" if SCRIPTS.name == "review" else SCRIPTS.parent
WORK = Path(".agent/temp/review")


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate-checklists", help="全定義を検証して観点一覧を返す")
    listing = commands.add_parser("list-checks", help="適用項目と必要な根拠を返す")
    listing.add_argument("--category", required=True)
    listing.add_argument("--subcategory")
    for command in ("validate-findings", "validate-verifications"):
        check = commands.add_parser(command, help="担当報告または統合検証の不備を返す")
        check.add_argument("--category", required=True)
        check.add_argument("--input", type=Path, required=True)
        check.add_argument(
            "--extra",
            nargs="?",
            type=int,
            const=1,
            metavar="番号",
            help="統合担当が発見した追加候補の提出単位（番号省略時は1）",
        )
    for command in ("decide", "validate-merge", "generate-report"):
        step = commands.add_parser(command, help="全報告から採否・統合・最終成果物を検証する")
        step.add_argument("--mode", choices=("pr", "diff"), required=True)
        if command == "generate-report":
            step.add_argument("--base", help="diff のベースコミット")
    return parser.parse_args()


def run(args: argparse.Namespace) -> str | dict[str, object] | list[dict[str, object]]:
    # 読み取り専用の担当者が実行してもキャッシュを作らない。
    sys.dont_write_bytecode = True
    from review_lib.checklist import load_catalog
    from review_lib.decision import assess, decide, submissions
    from review_lib.merge import merge, priorities
    from review_lib.report import generate
    from review_lib.schema import read_json, require
    from review_lib.validation import Sources

    catalog = load_catalog(REFERENCES)
    if args.command == "validate-checklists":
        return {
            key: {"name": c.name, "file": c.file, "subcategories": c.subcategories}
            for key, c in catalog.categories.items()
        }
    if args.command == "list-checks":
        return [asdict(catalog.checks[k]) for k in catalog.required(args.category, args.subcategory)]

    sources = Sources(WORK)
    leader = WORK / "leader"
    if args.command in ("validate-findings", "validate-verifications"):
        require(args.category in catalog.categories, f"観点 {args.category} が不正です")
        expected = None
        if args.command == "validate-verifications":
            reports = submissions(leader / "findings", args.category, catalog, sources, extra=args.extra)
            require(not reports[-1].error, "観点全体の担当報告が不採用です")
            expected = reports[-1].valid()
        report = assess(args.input, args.category, catalog, sources, extra=args.extra, expected=expected)
        if problems := report.problems():
            print(
                json.dumps(
                    {"errors": problems, "valid": list(report.valid()), "invalid_report": bool(report.error)},
                    ensure_ascii=False,
                )
            )
            sys.exit(1)
        return {"valid": list(report.valid())}

    review = decide(WORK, args.mode, catalog, sources)
    if args.command == "decide":
        return {
            "incomplete": review.incomplete,
            "accepted": list(review.accepted()),
            "rejected": {k: v.reasons for k, v in review.candidates.items() if not v.accepted},
        }
    final = merge(review, read_json(leader / "merged.json"), sources)
    if args.command == "validate-merge":
        return {
            "accepted": [k for k, v in final.items() if not v.failed],
            "rejected": {k: v.failed for k, v in final.items() if v.failed},
        }
    decision = priorities(read_json(leader / "priorities.json"), final, review)
    return generate(WORK, args.mode, args.base, catalog, review, final, decision)


if __name__ == "__main__":
    try:
        output = run(arguments())
        if isinstance(output, str):
            sys.stdout.write(output)
        else:
            print(json.dumps(output, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        sys.exit(f"レビュー処理エラー　{error}")
