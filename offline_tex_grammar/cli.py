"""Read-only command line grammar checking."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, check
from .checker import RULES


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check English prose without uploading or changing your files.")
    parser.add_argument("files", nargs="*", help="UTF-8 source files, or - for stdin")
    parser.add_argument("--format", choices=("latex", "plain"), default="latex")
    parser.add_argument("--language", choices=("en-US", "en-GB"), default="en-US")
    parser.add_argument("--ignore", action="append", default=[], metavar="RULE_ID")
    parser.add_argument("--json", action="store_true", help="emit a JSON object keyed by file name")
    parser.add_argument("--list-rules", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.list_rules:
        for rule in RULES:
            print(f"{rule.id}: {rule.message}")
        return 0
    if not args.files:
        parser.error("provide source files or - for stdin")
    results = {}
    try:
        for name in args.files:
            text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8-sig")
            results[name] = check(text, ignored_rules=args.ignore, language=args.language, format=args.format)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"offline-tex-grammar: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for name, issues in results.items():
            for issue in issues:
                pos = issue["start"]
                print(f'{name}:{pos["line"] + 1}:{pos["ch"] + 1}: {issue["message"]} [{issue["rule_id"]}]')
    return int(any(results.values()))
