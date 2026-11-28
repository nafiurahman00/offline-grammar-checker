# Offline TeX Grammar

A private companion to [Offline TeX Editor](https://github.com/offline-tex-editor/offline-tex-editor).
Checks English prose locally, understands common LaTeX markup, and offers individual fixes in CodeMirror.
No accounts, API keys, model downloads, network requests, or runtime dependencies for the checker itself.

This first version uses 14 conservative, inspectable rules. It catches repeated words, several pronoun and
demonstrative agreement errors, selected article errors, modal “of” mistakes, and redundant comparatives.
It is an initial grammar checker, not a full English parser, spelling dictionary, or Grammarly replacement.
US and British English share these grammar rules; spelling differences are not checked.

## Use in the editor

Requires Python 3.9+ and Offline TeX Editor 0.3.x. From this repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[editor]'
offline-tex-editor-grammar --root /path/to/your/latex/project --open
```

To develop against the neighboring editor checkout instead:

```bash
pip install -e ../offline-tex-editor -e .
offline-tex-editor-grammar --root examples --no-initial-compile --open
```

The launcher accepts the editor's usual arguments. Open **Grammar** in the lower-right corner and click
**Check now**, or enable **Check as I write** for checks after a short typing pause. The panel offers:

- Source highlights and explanations; click an issue to select its source.
- Individual fixes, applied through CodeMirror with normal undo support. Files are saved through the editor.
- Dismissal until the document changes, and ignored rules saved per project. **Reset ignored rules** restores them.
- Checks of the current `.tex`, `.ltx`, or `.txt` buffer, including unsaved text.

Suggestions are invalidated immediately after an edit or tab switch. Responses from earlier checks are discarded;
fixes require an exact match to the checked buffer. Automatic checking is initially off.

The adapter registers its routes and assets only in the launcher process. It does not modify the editor's source
or installed files. The normal `offline-tex-editor` command continues to launch the editor on its own.
The adapter targets the editor's internal 0.3.x APIs and will need review when that API changes.

## Command line

The standalone checker only needs `pip install -e .`.

```bash
offline-tex-grammar paper.tex chapters/intro.tex
offline-tex-grammar --json paper.tex
offline-tex-grammar --ignore REPEATED_WORD paper.tex
offline-tex-grammar --format plain notes.txt
offline-tex-grammar --list-rules
cat paper.tex | offline-tex-grammar --json -
```

Reads UTF-8 files without changing them. Exit codes: `0` no issues, `1` suggestions found, `2` invalid input or
read error. Text output uses one-based lines/columns; columns count UTF-16 units for consistency with the editor.
The maximum input is 200,000 characters per file. The checker does not resolve `\input` or traverse projects;
pass multiple files explicitly when using the CLI.

## Python API

```python
from offline_tex_grammar import check

issues = check(r"\textbf{They is ready.}")
# [{'rule_id': 'PLURAL_PRONOUN_AGREEMENT', ..., 'text': 'is', 'replacements': ['are']}]
```

`check(text, ignored_rules=(), language='en-US', format='latex')` returns JSON-compatible dictionaries with
`rule_id`, `message`, `severity`, `text`, `replacements`, `offset`, `length`, `start`, and `end`.
Offsets and position columns use **UTF-16 code units**; positions have zero-based `{line, ch}` fields.
These agree with JavaScript strings and CodeMirror 5, including non-BMP characters such as emoji.

With the editor adapter active, `POST /api/grammar/check` accepts a JSON object with the same parameters
(`text` required). It returns `{diagnostics, engine, version, offset_encoding, max_text_length}`.
`GET /api/grammar/rules` lists available rule IDs and messages. These endpoints inherit the editor's Host,
Origin, and JSON content-type checks and same-origin content policy. No second service or CORS configuration is needed.

## LaTeX handling and limits

The scanner masks syntax while preserving source positions. It skips comments, math delimiters and common math
environments, verbatim/listing/minted blocks, citation/reference keys, URLs, file paths, macro definitions, tables,
and unknown command arguments. It checks common prose arguments such as `\section`, `\caption`, `\footnote`,
`\emph`, `\textbf`, and the visible label of `\href`. Suggestions never replace stripped syntax.

This is a conservative scanner, not a TeX interpreter: it does not expand macros, interpret catcodes or conditional
branches, or understand every package. Prose inside unknown macros is skipped. Register transparent commands in
`latex.py` when adding package support. Intentional repetition can be dismissed or its rule ignored. The article
rules use selected known words rather than guessing pronunciation from initial letters.

## Development

```bash
pip install -e '.[editor]'
python -m unittest discover -s tests -v
npm test
```

The tests cover grammar examples and valid constructions, LaTeX exclusion and safe edits, Unicode/CRLF source
mapping, CLI behavior, HTTP integration, request validation, same-origin protections, and stale-fix rejection.
The runtime has no JavaScript build step. CI runs Python 3.9, 3.12, and 3.13 plus the Node tests.

An optional Playwright smoke test is in `tests/browser.cjs`. Start the grammar launcher on port 8979 against
a disposable project containing `main.tex` and `other.tex`, then run:

```bash
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/browser.cjs
```

Set `GRAMMAR_TEST_URL` to use another server, `CHROMIUM_PATH` to use an existing Chromium executable, or
`GRAMMAR_SCREENSHOT` to save the final browser view. The test changes unsaved buffers in that disposable project.

Future work: a larger evaluated academic-writing corpus, configurable custom macros, and an optional local
linguistic backend for broader grammar coverage. No backend currently sends text to a cloud service.
