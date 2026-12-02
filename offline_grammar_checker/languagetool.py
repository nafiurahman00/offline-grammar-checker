"""Optional local LanguageTool engine, with safe mapping back to LaTeX source.

The engine is installed separately; checks never download anything or use a cloud
endpoint. Its Java process is started lazily and stopped with the editor.
"""

import bisect
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

from .checker import RULE_IDS, check
from .dictionary import normalize_words
from .latex import BARRIER, mask_latex

DEFAULT_HOME = Path.home() / '.cache' / 'offline-grammar-checker' / 'LanguageTool-6.6'
LEGACY_HOME = Path.home() / '.cache' / 'offline-tex-grammar' / 'LanguageTool-6.6'
# TeX line wrapping/markup creates whitespace and fragment starts that do not
# describe the rendered document. Spelling rules remain enabled.
DISABLED_RULES = ('WHITESPACE_RULE', 'UPPERCASE_SENTENCE_START',
                  'UNLIKELY_OPENING_PUNCTUATION', 'THE_SUPERLATIVE')


class SourceMap:
    def __init__(self, source, format='latex'):
        self.source = source
        masked = mask_latex(source) if format == 'latex' else source
        self.text = ''
        indices, chars = [], []
        for i, char in enumerate(masked):
            if char == BARRIER:
                chars.extend('\n\n')
                indices.extend((None, None))
            elif char == source[i] or source[i] == '~' or not char.isspace():
                # A single TeX line break renders as a space. Preserve paragraph
                # boundaries; stripping commands must not join separate words.
                if char.isspace():
                    if chars and chars[-1] == ' ':
                        continue
                    chars.append(' ' if char not in '\r\n' else '\n')
                else:
                    chars.append(char)
                indices.append(i)
        self.text = ''.join(chars)
        self.indices = indices
        self.plain_utf16 = [0]
        for char in self.text:
            self.plain_utf16.append(self.plain_utf16[-1] + (2 if ord(char) > 0xFFFF else 1))
        self.source_utf16 = [0]
        self.lines = [0]
        for i, char in enumerate(source):
            self.source_utf16.append(self.source_utf16[-1] + (2 if ord(char) > 0xFFFF else 1))
            if char == '\n':
                self.lines.append(i + 1)

    def position(self, index):
        line = bisect.bisect_right(self.lines, index) - 1
        return {'line': line, 'ch': self.source_utf16[index] - self.source_utf16[self.lines[line]]}

    def diagnostic(self, match):
        offset, length = match.get('offset', -1), match.get('length', 0)
        if not isinstance(offset, int) or not isinstance(length, int) or offset < 0 or length <= 0:
            return None
        start = bisect.bisect_left(self.plain_utf16, offset)
        end = bisect.bisect_left(self.plain_utf16, offset + length)
        if end >= len(self.plain_utf16) or self.plain_utf16[start] != offset or self.plain_utf16[end] != offset + length:
            return None
        indices = self.indices[start:end]
        if not indices or any(index is None for index in indices):
            return None
        first, last = indices[0], indices[-1] + 1
        original = self.source[first:last]
        # Only exact, contiguous prose can be replaced; syntax is never removed.
        if original != self.text[start:end]:
            return None
        rule = match.get('rule', {})
        # Some article/usage rules (e.g. EN_A_VS_AN) also say "misspelling".
        # Only genuine spelling rules belong in a custom word dictionary.
        spelling = rule.get('issueType') == 'misspelling' and rule.get('category', {}).get('id') == 'TYPOS'
        return {'rule_id': 'LT:' + rule['id'], 'message': match['message'], 'severity': 'warning',
                'category': 'spelling' if spelling else 'grammar',
                'offset': self.source_utf16[first], 'length': self.source_utf16[last] - self.source_utf16[first],
                'start': self.position(first), 'end': self.position(last), 'text': original,
                'replacements': [item['value'] for item in match.get('replacements', [])[:5]]}


class LocalEngine:
    def __init__(self, home=None):
        configured = home or os.environ.get('OFFLINE_GRAMMAR_CHECKER_LANGUAGETOOL_HOME') or os.environ.get('OFFLINE_TEX_LANGUAGETOOL_HOME')
        default = DEFAULT_HOME
        if not (default / 'languagetool-server.jar').is_file() and (LEGACY_HOME / 'languagetool-server.jar').is_file():
            default = LEGACY_HOME
        self.home = Path(configured or default).expanduser().resolve()
        self.process = None
        self.log = None
        self.url = None
        self.lock = threading.Lock()
        self.opener = build_opener(ProxyHandler({}))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def available(self):
        return (self.home / 'languagetool-server.jar').is_file() and shutil.which('java') is not None

    def start(self):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return
            if not self.available:
                raise ValueError('Local LanguageTool is not installed, or Java is missing.')
            # LanguageTool binds to localhost by default; do not enable --public
            # or CORS. Only the Python adapter talks to this port.
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            log_dir = DEFAULT_HOME.parent
            log_dir.mkdir(parents=True, exist_ok=True)
            self.log = (log_dir / f'server-{os.getpid()}.log').open('ab')
            self.process = subprocess.Popen([
                'java', '-Xmx768m', '-cp', str(self.home / 'languagetool-server.jar'),
                'org.languagetool.server.HTTPServer', '--port', str(port),
            ], cwd=self.home, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)
            self.url = f'http://127.0.0.1:{port}/v2/check'
            for _ in range(300):
                if self.process.poll() is not None:
                    self.close()
                    raise ValueError('Local LanguageTool could not start; see its local cache log.')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.1):
                        return
                except OSError:
                    time.sleep(.1)
            self.close()
            raise ValueError('Local LanguageTool took too long to start.')

    def close(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        if self.log is not None:
            self.log.close()
            self.log = None

    def check(self, text, *, ignored_rules=(), language='en-US', format='latex', dictionary_words=()):
        vocabulary = normalize_words(dictionary_words)
        if not isinstance(ignored_rules, (list, tuple, set, frozenset)) or not all(isinstance(r, str) for r in ignored_rules):
            raise ValueError('ignored_rules must be a list of rule IDs')
        for rule in ignored_rules:
            if rule not in RULE_IDS and not re.fullmatch(r'LT:[A-Za-z0-9_]+', rule):
                raise ValueError('unknown rule ID: ' + rule)
        builtin = check(text, ignored_rules=[r for r in ignored_rules if r in RULE_IDS], language=language, format=format)
        source = SourceMap(text, format)
        words = len(re.findall(r'\b[^\W\d_]+\b', source.text))
        if not words:
            return [], words
        self.start()
        data = urlencode({'text': source.text, 'language': language,
                          'disabledRules': ','.join(DISABLED_RULES)}).encode()
        try:
            with self.opener.open(self.url, data=data, timeout=45) as response:
                result = json.load(response)
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            raise ValueError('Local LanguageTool check failed: ' + str(error)) from error
        matched = []
        for match in result.get('matches', []):
            issue = source.diagnostic(match)
            if issue is not None:
                matched.append(issue)
        diagnostics = [issue for issue in matched if issue['rule_id'] not in ignored_rules
                       and not (issue['category'] == 'spelling' and issue['text'].casefold() in vocabulary)]
        # Prefer the fuller engine's explanation when the starter rules overlap.
        # Even an ignored LT match covers its starter equivalent; do not bring
        # the same suggestion back under a different rule ID.
        for issue in builtin:
            if not any(d['offset'] < issue['offset'] + issue['length'] and issue['offset'] < d['offset'] + d['length'] for d in matched):
                diagnostics.append(issue)
        return sorted(diagnostics, key=lambda d: (d['offset'], d['rule_id'])), words
