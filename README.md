# Offline Grammar Checker

Previously named `offline-tex-grammar`. The package and standalone command are now
`offline-grammar-checker`; Python imports use `offline_grammar_checker`. Reinstall the renamed package
and update the editor checkout when upgrading. Existing LanguageTool caches are reused automatically.

A companion to [Offline TeX Editor](https://github.com/offline-tex-editor/offline-tex-editor).
Checks English prose locally, understands common LaTeX markup, and offers individual fixes in CodeMirror.
No accounts, API keys, or cloud calls. The starter checker has no runtime dependencies; the optional fuller
engine uses a separately installed local LanguageTool server and Java.

The starter engine uses 14 conservative, inspectable rules. It catches repeated words, several pronoun and
demonstrative agreement errors, selected article errors, modal “of” mistakes, and redundant comparatives.
It is not a full English parser or spelling dictionary. For spelling suggestions and broader grammar coverage, install
LanguageTool locally with the setup command below. The adapter discovers it automatically, starts it lazily
on localhost, and stops its process when the editor exits. LanguageTool's local server excludes its cloud AI rules.
See the [official server documentation](https://dev.languagetool.org/http-server.html).
US and British English share the starter grammar rules. LanguageTool checks spelling using the selected
`en-US` or `en-GB` dictionary; choose English (US/UK) in the panel or pass `--language` on the CLI.

## Use in the editor

With the editor from PyPI (0.4.0 or later), install this package from GitHub into the editor's environment:

```bash
pip install \
  git+https://github.com/offline-tex-editor/offline-grammar-checker.git
offline-tex-editor --grammar --root /path/to/your/latex/project --open
```

With pipx, use `pipx inject offline-tex-editor git+https://github.com/offline-tex-editor/offline-grammar-checker.git`.

To work on both repositories, install both checkouts in the same environment instead:

```bash
python -m pip install -e /path/to/offline-tex-editor -e /path/to/offline-grammar-checker
python -m offline_grammar_checker.setup
offline-tex-editor --grammar --root /path/to/your/latex/project --open
```

The editor checkout must include the optional `--grammar` integration. A neighboring checkout also works
with `./start.sh --grammar`, without installing either package. See the editor's
[complete integration guide](https://github.com/offline-tex-editor/offline-tex-editor/blob/main/docs/grammar-integration.md)
for fresh installation, Windows, engine setup, verification, updates, and troubleshooting. Contributor-facing
adapter details are in [Editor integration](docs/editor-integration.md).

Requires Python 3.9+ and Offline TeX Editor 0.3.x or 0.4.x (the `--grammar` option needs 0.4.0 or later from
PyPI). From this repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[editor]'
python -m offline_grammar_checker.setup
offline-tex-editor-grammar --root /path/to/your/latex/project --open
```

The setup command needs Java and downloads a pinned, checksum-verified LanguageTool 6.6 distribution once
(about 240 MiB) from languagetool.org into `~/.cache/offline-grammar-checker/`. Checks then work offline.
Set `OFFLINE_GRAMMAR_CHECKER_LANGUAGETOOL_HOME` to use an existing local distribution. The previous
`OFFLINE_TEX_LANGUAGETOOL_HOME` setting and `~/.cache/offline-tex-grammar/LanguageTool-6.6` installation
remain supported, so existing users do not need to download the engine again. Without LanguageTool, the editor clearly
reports that it is using only the 14 starter grammar rules, with spelling unavailable. No check downloads an engine automatically.

To develop against the neighboring editor checkout instead:

```bash
pip install -e ../offline-tex-editor -e .
offline-tex-editor-grammar --root examples --no-initial-compile --open
```

The launcher accepts the editor's usual arguments. Open **Grammar** using the **A with a checkmark** icon in the left sidebar and click
**Check now**, or enable **Check as I write** for checks after a short typing pause. The panel offers:

- Grammar and spelling suggestions with source highlights and explanations; click an issue to select its source.
- Files with suggestions have an amber **A with a checkmark** icon in the file tree. Its tooltip gives the count;
  click it to open that file's grammar review. Markers survive filtering and folder expansion and are cleared
  when the checked text changes. Run **Check project** to find suggestions throughout the project.
- Individual fixes, applied through CodeMirror with normal undo support. Files are saved through the editor.
- Dismissal until the document changes, and ignored rules saved per project. **Reset ignored rules** restores them.
- **Add to dictionary** on spelling suggestions accepts that word throughout the project, ignoring case.
  Expand **Project dictionary** to add words manually or remove them. Words persist in this browser for
  this project and apply to both US and UK English. They are separate from ignored rules, leave grammar
  checks enabled, and are not shared with other browsers or the browser's built-in spell checker.
- Checks of the current `.tex`, `.ltx`, or `.txt` buffer, including unsaved text.
- **Check project** reviews `.tex`/`.ltx` source files and groups suggestions by file; open a result to review
  and apply fixes. It uses saved files plus the current unsaved buffer. Other unsaved tabs are checked when opened.
- When the main file has no direct issues and contains `\input`/`\include`, checking follows up with a project
  review automatically. The panel identifies the file or project, word count, and engine used.

Suggestions are invalidated immediately after an edit or tab switch. Responses from earlier checks are discarded;
fixes require an exact match to the checked buffer. Automatic checking is initially off.

The adapter registers its routes and assets only in the launcher process. It does not modify the editor's source
or installed files. The normal `offline-tex-editor` command without `--grammar` launches the editor on its own.
The adapter targets the editor's internal 0.3.x and 0.4.x APIs and will need review when that API changes.

## Command line

Install the standalone checker with `pip install -e .`. It automatically uses local LanguageTool for grammar
and spelling when available, reusing one Java process for all files. Without LanguageTool it warns on stderr
and uses the 14 starter grammar rules. Use `--engine languagetool` to require spelling support, or
`--engine builtin` to explicitly use starter grammar rules only.

```bash
offline-grammar-checker paper.tex chapters/intro.tex
offline-grammar-checker --json paper.tex
offline-grammar-checker --ignore REPEATED_WORD paper.tex
offline-grammar-checker --format plain --language en-GB notes.txt
offline-grammar-checker --engine languagetool paper.tex
offline-grammar-checker --accept-word FBSDetector --accept-word MyProtocol paper.tex
offline-grammar-checker --list-rules
cat paper.tex | offline-grammar-checker --json -
```

Reads UTF-8 files without changing them. Exit codes: `0` no issues, `1` suggestions found, `2` invalid input or
read error, including an unavailable explicitly requested engine. Text output uses one-based lines/columns; columns count UTF-16 units for consistency with the editor.
The maximum input is 200,000 characters per file. The checker does not resolve `\input` or traverse projects;
pass multiple files explicitly when using the CLI.

## Python API

```python
from offline_grammar_checker import check

issues = check(r"\textbf{A mispelled word.}", engine="languagetool")
# Includes a spelling suggestion with text="mispelled" and replacement "misspelled".
```

`check(text, ignored_rules=(), language='en-US', format='latex', engine='auto', dictionary_words=())` returns JSON-compatible dictionaries with
`rule_id`, `message`, `severity`, `category` (`grammar`/`spelling`), `text`, `replacements`, `offset`, `length`, `start`, and `end`.
Offsets and position columns use **UTF-16 code units**; positions have zero-based `{line, ch}` fields.
These agree with JavaScript strings and CodeMirror 5, including non-BMP characters such as emoji.
The default `auto` engine uses local LanguageTool when available and otherwise returns starter grammar
suggestions. Select `engine='languagetool'` to require grammar and spelling, or `engine='builtin'` for
dependency-free grammar rules. For repeated checks, use `with LocalEngine() as engine:` from
`offline_grammar_checker.languagetool`; its `check()` returns `(diagnostics, checked_words)` and reuses Java.
Pass `dictionary_words=['FBSDetector']` to accept custom spellings without suppressing grammar warnings.
Entries must be nonempty strings without whitespace; matching ignores case. The CLI equivalent is the
repeatable `--accept-word WORD` option. API and CLI vocabulary is supplied per call, without modifying
the LanguageTool installation or another project's vocabulary.

With the editor adapter active, `POST /api/grammar/check` accepts a JSON object with the same parameters
(`text` required). It returns `{diagnostics, engine, spelling_available, checked_words, version, offset_encoding, max_text_length}`.
`spelling_available` is true only with LanguageTool. `checked_words` reports the amount of prose reviewed; `engine` is `builtin` or `languagetool`.
`GET /api/grammar/rules` lists the starter rule IDs and messages. LanguageTool issues have `LT:`-prefixed rule IDs,
which can also be ignored. These endpoints inherit the editor's Host,
Origin, and JSON content-type checks and same-origin content policy. No second service or CORS configuration is needed.

## LaTeX handling and limits

The scanner masks syntax while preserving source positions. It skips comments, math delimiters and common math
environments, verbatim/listing/minted blocks, citation/reference keys, URLs, file paths, macro definitions, tables,
and unknown command arguments. It checks common prose arguments such as `\section`, `\caption`, `\footnote`,
`\emph`, `\textbf`, and the visible label of `\href`. Accents such as `\"o` and `\H{o}`, and optional
hyphens (`\-`), are read as part of the word. Suggestions never replace stripped syntax.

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
contiguous source span. It includes spelling suggestions and suppresses layout whitespace and selected punctuation/heading rules
that produce noise on stripped TeX. Add technical terms and names to the project dictionary as needed.

Future work: a larger evaluated academic-writing corpus and configurable custom macros.
No backend sends text to a cloud service.
