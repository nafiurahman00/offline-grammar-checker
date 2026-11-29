import http.client
import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from urllib.parse import unquote

from offline_grammar_checker.editor import MAX_REQUEST_BYTES, integration

try:
    from offline_tex_editor import server as editor
except ImportError:
    editor = None


@unittest.skipIf(editor is None, 'install the editor extra to run integration tests')
class EditorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        (root / 'main.tex').write_text('\\documentclass{article}\n\\begin{document}Hello.\\end{document}', encoding='utf-8')
        editor.configure(root)
        self.original = editor.Handler
        self.extension = integration(editor, engine='builtin')
        self.extension.__enter__()
        self.server = editor.Server(('127.0.0.1', 0), editor.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.extension.__exit__(None, None, None)
        self.directory.cleanup()
        self.assertIs(editor.Handler, self.original)
        self.assertNotIn('/api/grammar/check', editor.POST_ROUTES)
        self.assertNotIn('grammar-static', editor.STATIC)

    def request(self, path, body=None, headers=None):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request('GET' if body is None else 'POST', path,
                               body=json.dumps(body) if body is not None else None,
                               headers=headers or ({'Content-Type': 'application/json'} if body is not None else {}))
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_injected_page_and_assets(self):
        code, headers, body = self.request('/')
        self.assertEqual(code, 200)
        self.assertIn(b'/grammar-static/grammar.js', body)
        self.assertIn(b'/grammar-static/grammar.css', body)
        self.assertIn(b'id="grammarTab" data-tab="grammar" role="tab"', body)
        self.assertIn(b'id="grammarPane" class="pane" role="tabpanel"', body)
        self.assertIn("script-src 'self'", headers['Content-Security-Policy'])
        for path in ('grammar.js', 'grammar.css', 'diagnostics.js', 'filemarks.js'):
            self.assertEqual(self.request('/grammar-static/' + path)[0], 200)
        self.assertEqual(self.request('/grammar-static/../editor.py')[0], 404)

    def test_check_and_rule_catalog(self):
        code, _, body = self.request('/api/grammar/check', {'text': '😀 They is ready.'})
        self.assertEqual(code, 200)
        result = json.loads(body)
        self.assertEqual(result['offset_encoding'], 'utf-16')
        self.assertEqual(result['diagnostics'][0]['start'], {'line': 0, 'ch': 8})
        self.assertEqual(self.request('/api/grammar/rules')[0], 200)

    def test_editor_downloads_preserve_archives_and_bibliography_notes(self):
        root = Path(self.directory.name)
        (root / 'refs.bib').write_text('@book{sample,title={Sample}}', encoding='utf-8')
        code, headers, body = self.request('/api/export?kind=sources')
        self.assertEqual(code, 200)
        self.assertEqual(headers['Content-Type'], 'application/zip')
        self.assertNotIn('X-Export-Note', headers)
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertEqual(sorted(archive.namelist()), ['main.tex', 'refs.bib'])
        code, headers, body = self.request('/api/export?kind=submission')
        self.assertEqual(code, 200)
        self.assertIn('no .bbl', unquote(headers['X-Export-Note']))
        (root / 'build').mkdir()
        (root / 'build/main.bbl').write_text('Compiled bibliography', encoding='utf-8')
        code, headers, body = self.request('/api/export?kind=submission')
        self.assertEqual(code, 200)
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertEqual(sorted(archive.namelist()), ['main.bbl', 'main.tex', 'refs.bib'])
            self.assertEqual(archive.read('main.bbl'), b'Compiled bibliography')

    def test_nested_launch_reuses_one_integration(self):
        handler = editor.Handler
        with integration(editor):
            self.assertIs(editor.Handler, handler)
            code, _, body = self.request('/')
            self.assertEqual(code, 200)
            self.assertEqual(body.count(b'id="grammarTab"'), 1)
            self.assertEqual(body.count(b'id="grammarPane"'), 1)
        self.assertIs(editor.Handler, handler)

    def test_editor_security_applies_to_grammar(self):
        for headers in ({'Content-Type': 'text/plain'},
                        {'Content-Type': 'application/json', 'Origin': 'https://evil.test'},
                        {'Content-Type': 'application/json', 'Host': 'evil.test'}):
            self.assertEqual(self.request('/api/grammar/check', {'text': 'They is'}, headers)[0], 403)

    def test_bad_requests(self):
        for body in ({}, {'text': None}, {'text': 10}, ['They is'],
                     {'text': 'Word.', 'dictionary_words': 'Word'},
                     {'text': 'Word.', 'dictionary_words': ['two words']},
                     {'text': 'They is', 'ignored_rules': ['invalid']}, {'text': 'x' * 200_001}):
            self.assertEqual(self.request('/api/grammar/check', body)[0], 400)
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request('POST', '/api/grammar/check', body='{}',
                               headers={'Content-Type': 'application/json', 'Content-Length': str(MAX_REQUEST_BYTES + 1)})
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            response.read()
        finally:
            connection.close()


if __name__ == '__main__':
    unittest.main()
