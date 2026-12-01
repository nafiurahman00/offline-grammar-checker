# Editor integration for contributors

User installation and operation are documented in the editor's
[integration guide](https://github.com/offline-tex-editor/offline-tex-editor/blob/main/docs/grammar-integration.md).
The code here targets Offline TeX Editor 0.4.x (and still runs with 0.3.x). Keep the companion in its own
repository; do not vendor it, its downloaded LanguageTool distribution, or local manuscript files into the editor
repository.

## Startup and ownership

The public editor's `offline_tex_editor/grammar.py` loads this package only when `--grammar` is requested.
It prefers an installed package, then a neighboring `offline-grammar-checker` checkout. It enters
`offline_grammar_checker.editor.integration(server)` for the editor's lifetime. The companion command
`offline-tex-editor-grammar` enters the same context before calling `server.main()`.

The context owns a Handler subclass, additions to `GET_ROUTES`, `POST_ROUTES`, and `STATIC`, and an optional
`LocalEngine`. It restores the original handler and registries on exit, including startup failure, and stops
its Java child. Nested entry reuses the active integration so the page and routes are installed only once.

No default editor imports depend on the companion or Java. Tests in the public repository must also run
without the companion installed; the real-companion launch test skips when its checkout is absent.

## Server contract

| Editor surface | Companion use |
|---|---|
| `Handler.send(code, body, ctype, csp, **kwargs)` | Add the sidebar tab/pane and same-origin CSS/module references to the root HTML; forward extra response headers used by downloads. |
| `Handler.body()` | Cap grammar JSON requests at 2 MiB before reading them. |
| `Handler.refused()` / normal POST routing | Preserve the editor's Host, Origin, and JSON content-type checks. |
| `STATIC` | Serve `grammar-static` from this package's `static/` directory. |
| `POST_ROUTES` | Register `/api/grammar/check`. |
| `GET_ROUTES` | Register `/api/grammar/rules`, the starter rule catalog. |

Checks accept `text`, `ignored_rules`, `dictionary_words`, `language` (`en-US`/`en-GB`), and `format` (`latex`/`plain`). Inputs
are limited to 200,000 characters per file. Results include `diagnostics`, `engine`, `checked_words`,
`spelling_available`, `version`, `offset_encoding`, and `max_text_length`. No filesystem paths or remote backend URLs are accepted
by the check endpoint. LanguageTool rule IDs are prefixed with `LT:`; the starter IDs are unprefixed. Diagnostics include `category` (`grammar` or `spelling`).
Spelling is available only with LanguageTool; fallback responses explicitly report `spelling_available: false`.
The panel saves its US/UK language selection per project and sends it for file and project checks.
Custom dictionary words are saved per project in browser storage and sent with each check. Only spelling
diagnostics matching those words (ignoring case) are suppressed; grammar rules remain active. Removing
a word restores its suggestions on the next check. Resetting ignored rules preserves the dictionary.

## Browser contract

The adapter inserts `#grammarTab` under `#sideTabs` and `#grammarPane` under `#side` before the editor's
module initialization. The tab uses the editor's normal `data-tab`, `role`, active styling, and selection storage.
`static/grammar.js` imports the existing `/static/util.js` and `/static/editor.js` modules. It uses `app.project`,
`app.openFile`, `app.showTab`, `app.onFileOpened`, CodeMirror's current document/events, and the existing file APIs.

`static/filemarks.js` adds file-row markers through a MutationObserver on `#files`, without changing the
editor's file renderer. It uses `.f[data-path]` and `.nm`, wraps `app.filesChanged`, and uses `app.docOf` when
available to validate cached snapshots and watch document changes. Preserve existing callbacks when wrapping
them. The normal editor must also fall back to Files if its stored sidebar selection names an absent extension.

Positions use zero-based CodeMirror `{line, ch}` coordinates and UTF-16 offsets. LanguageTool receives extracted
prose over localhost; only corrections that map to exact, contiguous original source spans are offered. The UI
also checks the current document, full source snapshot, and target text before applying any replacement.
Typing or tab changes invalidate pending requests; old responses must not restore stale highlights or markers.

Project checking uses the editor's file list and file-read API, with the current buffer substituted for its saved
version. Other unsaved tabs are rechecked when opened. No project check saves or rewrites source files.

## Validate changes

Install both checkouts in one environment, then run:

```bash
python -m pip install build
python -m unittest discover -s tests -v
npm test
python -m build
```

Run the editor's Python and JavaScript suites from its checkout as well. The optional real LanguageTool test
runs when Java and the locally installed engine are present; CI without that installation skips it.

For the browser smoke test, use a disposable project containing `main.tex` with known grammar issues and a
clean `other.tex`. Start the editor with `--grammar --port 8979 --no-initial-compile`, then run `tests/browser.cjs`
as described in the README. It checks navigation, project review, file markers, redraws, fixes, undo, ignored
rules, and stale replies. It edits only unsaved buffers; do not aim it at a working manuscript.

When changing the editor's routing, HTML structure, file renderer, or module API, review this contract and test
both normal and grammar-enabled startup. Keep package installation/launch examples aligned across the two READMEs.
