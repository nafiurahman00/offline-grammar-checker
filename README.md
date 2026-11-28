# Offline TeX Grammar

A private companion to [Offline TeX Editor](https://github.com/offline-tex-editor/offline-tex-editor).
Checks English prose locally, understands common LaTeX markup, and offers individual fixes in CodeMirror.
No accounts, API keys, or cloud calls. The starter checker has no runtime dependencies; the optional fuller
engine uses a separately installed local LanguageTool server and Java.

The starter engine uses 14 conservative, inspectable rules. It catches repeated words, several pronoun and
demonstrative agreement errors, selected article errors, modal “of” mistakes, and redundant comparatives.
It is not a full English parser or spelling dictionary. For broader grammar coverage in the editor, install
LanguageTool locally with the setup command below. The adapter discovers it automatically, starts it lazily
on localhost, and stops its process when the editor exits. LanguageTool's local server excludes its cloud AI rules.
See the [official server documentation](https://dev.languagetool.org/http-server.html).
US and British English share these grammar rules; spelling differences are not checked.

## Use in the editor

For the normal `offline-tex-editor --grammar` command, install both checkouts in the same environment:

```bash
python -m pip install -e /path/to/offline-tex-editor -e /path/to/offline-tex-grammar
python -m offline_tex_grammar.setup
offline-tex-editor --grammar --root /path/to/your/latex/project --open
```

The editor checkout must include the optional `--grammar` integration. A neighboring checkout also works
with `./start.sh --grammar`, without installing either package. See the editor's
[complete integration guide](https://github.com/offline-tex-editor/offline-tex-editor/blob/main/docs/grammar-integration.md)
for fresh installation, Windows, engine setup, verification, updates, and troubleshooting. Contributor-facing
adapter details are in [Editor integration](docs/editor-integration.md).

Requires Python 3.9+ and Offline TeX Editor 0.3.x. From this repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[editor]'
python -m offline_tex_grammar.setup
offline-tex-editor-grammar --root /path/to/your/latex/project --open
```

The setup command needs Java and downloads a pinned, checksum-verified LanguageTool 6.6 distribution once
(about 240 MiB) from languagetool.org into `~/.cache/offline-tex-grammar/`. Checks then work offline.
Set `OFFLINE_TEX_LANGUAGETOOL_HOME` to use an existing local distribution. Without it, the editor clearly
reports that it is using only the 14 starter rules. No check downloads an engine automatically.

To develop against the neighboring editor checkout instead:

```bash
pip install -e ../offline-tex-editor -e .
offline-tex-editor-grammar --root examples --no-initial-compile --open
```

The launcher accepts the editor's usual arguments. Open **Grammar** using the **A with a checkmark** icon in the left sidebar and click
**Check now**, or enable **Check as I write** for checks after a short typing pause. The panel offers:

- Source highlights and explanations; click an issue to select its source.
- Files with suggestions have an amber **A with a checkmark** icon in the file tree. Its tooltip gives the count;
  click it to open that file's grammar review. Markers survive filtering and folder expansion and are cleared
  when the checked text changes. Run **Check project** to find suggestions throughout the project.
- Individual fixes, applied through CodeMirror with normal undo support. Files are saved through the editor.
- Dismissal until the document changes, and ignored rules saved per project. **Reset ignored rules** restores them.
- Checks of the current `.tex`, `.ltx`, or `.txt` buffer, including unsaved text.
- **Check project** reviews `.tex`/`.ltx` source files and groups suggestions by file; open a result to review
  and apply fixes. It uses saved files plus the current unsaved buffer. Other unsaved tabs are checked when opened.
- When the main file has no direct issues and contains `\input`/`\include`, checking follows up with a project
  review automatically. The panel identifies the file or project, word count, and engine used.

Suggestions are invalidated immediately after an edit or tab switch. Responses from earlier checks are discarded;
fixes require an exact match to the checked buffer. Automatic checking is initially off.

The adapter registers its routes and assets only in the launcher process. It does not modify the editor's source
or installed files. The normal `offline-tex-editor` command without `--grammar` launches the editor on its own.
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
(`text` required). It returns `{diagnostics, engine, checked_words, version, offset_encoding, max_text_length}`.
`checked_words` reports the amount of prose reviewed; `engine` is `builtin` or `languagetool`.
`GET /api/grammar/rules` lists the starter rule IDs and messages. LanguageTool issues have `LT:`-prefixed rule IDs,
which can also be ignored. These endpoints inherit the editor's Host,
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

The local LanguageTool adapter checks extracted prose and maps every offered replacement back to an exact,
contiguous source span. It suppresses spelling, layout whitespace, and selected punctuation/heading rules that
produce noise on stripped TeX. The Python `check()` function and CLI continue to use the 14 starter rules.

Future work: a larger evaluated academic-writing corpus, configurable custom macros, and project vocabulary.
No backend sends text to a cloud service.
