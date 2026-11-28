"""Optional adapter for Offline TeX Editor 0.3.x.

The launcher installs routes and a Handler subclass only in its own process. It
does not patch editor files, fork the editor, or open a second HTTP service.
"""

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, check
from .checker import MAX_TEXT_LENGTH, RULES

STATIC = Path(__file__).resolve().parent / "static"
MAX_REQUEST_BYTES = 2 * 1024 * 1024


def check_request(body):
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    diagnostics = check(body.get("text"), ignored_rules=body.get("ignored_rules", []),
                        language=body.get("language", "en-US"), format=body.get("format", "latex"))
    return {"diagnostics": diagnostics, "engine": "builtin", "version": __version__,
            "offset_encoding": "utf-16", "max_text_length": MAX_TEXT_LENGTH}


@contextmanager
def integration(editor):
    """Temporarily extend the editor; restore its globals even if startup fails."""
    original_handler = editor.Handler
    post_routes = dict(editor.POST_ROUTES)
    get_routes = dict(editor.GET_ROUTES)
    static = dict(editor.STATIC)

    class GrammarHandler(original_handler):
        def body(self):
            if urlsplit(self.path).path == "/api/grammar/check":
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or length > MAX_REQUEST_BYTES:
                    self.close_connection = True
                    raise ValueError("grammar request exceeds 2 MB")
            return super().body()

        def send(self, code, body, ctype="application/json", csp="frame-ancestors 'none'"):
            if code == 200 and ctype.startswith("text/html") and urlsplit(self.path).path in ("/", "/index.html"):
                body = body.replace(b"</head>", b'<link rel="stylesheet" href="/grammar-static/grammar.css"></head>')
                body = body.replace(b"</body>", b'<script type="module" src="/grammar-static/grammar.js"></script></body>')
            return super().send(code, body, ctype, csp)

    try:
        editor.Handler = GrammarHandler
        editor.STATIC["grammar-static"] = STATIC
        editor.POST_ROUTES["/api/grammar/check"] = check_request
        editor.GET_ROUTES["/api/grammar/rules"] = lambda query: {
            "rules": [{"id": rule.id, "message": rule.message} for rule in RULES]}
        yield
    finally:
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
    if not editor_version.startswith("0.3."):
        raise SystemExit(f"This adapter supports Offline TeX Editor 0.3.x; found {editor_version}")
    with integration(server):
        server.main(argv)
