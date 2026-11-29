"""Read-only command line grammar and spelling checking."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .checker import RULES, check
from .languagetool import LocalEngine


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check English prose without uploading or changing your files.")
    parser.add_argument("files", nargs="*", help="UTF-8 source files, or - for stdin")
    parser.add_argument("--format", choices=("latex", "plain"), default="latex")
    parser.add_argument("--language", choices=("en-US", "en-GB"), default="en-US")
    parser.add_argument("--engine", choices=("auto", "builtin", "languagetool"), default="auto",
                        help="auto uses local LanguageTool for grammar and spelling when installed; builtin checks grammar only")
    parser.add_argument("--ignore", action="append", default=[], metavar="RULE_ID")
    parser.add_argument("--accept-word", action="append", default=[], metavar="WORD",
                        help="accept a custom spelling (repeat for multiple words; case-insensitive)")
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
        with LocalEngine() as engine:
            use_local = args.engine != 'builtin' and engine.available
            if args.engine == 'languagetool' and not use_local:
                raise ValueError('Local LanguageTool is not installed, or Java is missing. '
                                 'Run python -m offline_grammar_checker.setup after installing Java.')
            if args.engine == 'auto' and not use_local:
                print('Using 14 starter grammar rules; spelling requires local LanguageTool. '
                      'Run python -m offline_grammar_checker.setup after installing Java.', file=sys.stderr)
            for name in args.files:
                text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8-sig")
                options = dict(ignored_rules=args.ignore, language=args.language, format=args.format,
                               dictionary_words=args.accept_word)
                results[name] = engine.check(text, **options)[0] if use_local else check(text, **options)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"offline-grammar-checker: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for name, issues in results.items():
            for issue in issues:
                pos = issue["start"]
                print(f'{name}:{pos["line"] + 1}:{pos["ch"] + 1}: {issue["message"]} [{issue["rule_id"]}]')
    return int(any(results.values()))
