"""Optional adapter for Offline TeX Editor 0.3.x and 0.4.x.

The launcher installs routes and a Handler subclass only in its own process. It
does not patch editor files, fork the editor, or open a second HTTP service.
"""

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .checker import MAX_TEXT_LENGTH, RULES, check
from .languagetool import LocalEngine, SourceMap

STATIC = Path(__file__).resolve().parent / "static"
MAX_REQUEST_BYTES = 2 * 1024 * 1024
SIDEBAR_TAB = b'''<button id="grammarTab" data-tab="grammar" role="tab" aria-label="Grammar"
    aria-controls="grammarPane" aria-selected="false" title="Check English grammar and spelling">
    <svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="m3 17 5-13 5 13M5 12h6M15 17l3 3 5-6"/></svg>
    </button>'''
SIDEBAR_PANE = b'<div id="grammarPane" class="pane" role="tabpanel" aria-labelledby="grammarTab" hidden></div>'


def check_request(body, engine=None):
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    options = dict(ignored_rules=body.get("ignored_rules", []), language=body.get("language", "en-US"),
                   format=body.get("format", "latex"), dictionary_words=body.get("dictionary_words", []))
    if engine is not None and engine.available:
        diagnostics, words = engine.check(body.get('text'), **options)
        engine_name = 'languagetool'
    else:
        diagnostics = check(body.get('text'), **options)
        words = len(SourceMap(body['text'], options['format']).text.split())
        engine_name = 'builtin'
    return {"diagnostics": diagnostics, "engine": engine_name, "checked_words": words, "version": __version__,
            "spelling_available": engine_name == 'languagetool',
            "offset_encoding": "utf-16", "max_text_length": MAX_TEXT_LENGTH}


@contextmanager
def integration(editor, *, engine='auto'):
    """Temporarily extend the editor; restore its globals even if startup fails."""
    if getattr(editor.Handler, '_grammar_enabled', False):
        yield
        return
    original_handler = editor.Handler
    post_routes = dict(editor.POST_ROUTES)
    get_routes = dict(editor.GET_ROUTES)
    static = dict(editor.STATIC)
    local_engine = LocalEngine() if engine == 'auto' else None

    class GrammarHandler(original_handler):
        _grammar_enabled = True

        def body(self):
            if urlsplit(self.path).path == "/api/grammar/check":
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or length > MAX_REQUEST_BYTES:
                    self.close_connection = True
                    raise ValueError("grammar request exceeds 2 MB")
            return super().body()

        def send(self, code, body, ctype="application/json", csp="frame-ancestors 'none'", **kwargs):
            if code == 200 and ctype.startswith("text/html") and urlsplit(self.path).path in ("/", "/index.html"):
                body = body.replace(b"</head>", b'<link rel="stylesheet" href="/grammar-static/grammar.css"></head>')
                body = body.replace(b"</nav>", SIDEBAR_TAB + b"</nav>", 1)
                body = body.replace(b"</aside>", SIDEBAR_PANE + b"</aside>", 1)
                body = body.replace(b"</body>", b'<script type="module" src="/grammar-static/grammar.js"></script></body>')
            return super().send(code, body, ctype, csp, **kwargs)

    try:
        editor.Handler = GrammarHandler
        editor.STATIC["grammar-static"] = STATIC
        editor.POST_ROUTES["/api/grammar/check"] = lambda body: check_request(body, local_engine)
        editor.GET_ROUTES["/api/grammar/rules"] = lambda query: {
            "rules": [{"id": rule.id, "message": rule.message} for rule in RULES]}
        yield
    finally:
        if local_engine is not None:
            local_engine.close()
        editor.Handler = original_handler
        editor.POST_ROUTES.clear()
        editor.POST_ROUTES.update(post_routes)
        editor.GET_ROUTES.clear()
        editor.GET_ROUTES.update(get_routes)
        editor.STATIC.clear()
        editor.STATIC.update(static)


def main(argv=None):
    try:
        from offline_tex_editor import __version__ as editor_version
        from offline_tex_editor import server
    except ImportError:
        raise SystemExit('Install the editor extra first: pip install -e ".[editor]"')
    if not editor_version.startswith(("0.3.", "0.4.")):
        raise SystemExit(f"This adapter supports Offline TeX Editor 0.3.x and 0.4.x; found {editor_version}")
    with integration(server):
        server.main(argv)
