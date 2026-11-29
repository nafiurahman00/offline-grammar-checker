import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from offline_grammar_checker import check
from offline_grammar_checker.cli import main
from offline_grammar_checker.editor import check_request
from offline_grammar_checker.languagetool import LocalEngine


class EngineSelectionTests(unittest.TestCase):
    def test_renamed_cache_reuses_legacy_installation_and_env_settings(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root = Path(directory)
            current, legacy = root / 'current', root / 'legacy'
            legacy.mkdir()
            (legacy / 'languagetool-server.jar').touch()
            with patch('offline_grammar_checker.languagetool.DEFAULT_HOME', current), \
                    patch('offline_grammar_checker.languagetool.LEGACY_HOME', legacy):
                self.assertEqual(LocalEngine().home, legacy)
                current.mkdir()
                (current / 'languagetool-server.jar').touch()
                self.assertEqual(LocalEngine().home, current)
                with patch.dict(os.environ, {'OFFLINE_TEX_LANGUAGETOOL_HOME': str(legacy)}):
                    self.assertEqual(LocalEngine().home, legacy)
                    with patch.dict(os.environ, {'OFFLINE_GRAMMAR_CHECKER_LANGUAGETOOL_HOME': str(current)}):
                        self.assertEqual(LocalEngine().home, current)
                        self.assertEqual(LocalEngine(home=legacy).home, legacy)

    def test_builtin_is_explicitly_grammar_only(self):
        result = check_request({'text': 'They is mispelled.'})
        self.assertEqual(result['engine'], 'builtin')
        self.assertFalse(result['spelling_available'])
        self.assertEqual(result['diagnostics'][0]['category'], 'grammar')
        self.assertEqual(check('A mispelled word.', engine='builtin'), [])

    def test_auto_api_and_editor_return_spelling(self):
        diagnostic = {'category': 'spelling', 'text': 'mispelled', 'replacements': ['misspelled']}
        with patch('offline_grammar_checker.languagetool.LocalEngine', autospec=True) as factory:
            engine = factory.return_value.__enter__.return_value
            engine.available = True
            engine.check.return_value = ([diagnostic], 3)
            self.assertEqual(check('A mispelled word.'), [diagnostic])
            result = check_request({'text': 'A mispelled word.', 'language': 'en-GB'}, engine)
            self.assertTrue(result['spelling_available'])
            self.assertEqual(result['diagnostics'], [diagnostic])
            engine.check.assert_called_with('A mispelled word.', ignored_rules=[], language='en-GB', format='latex', dictionary_words=[])
            factory.return_value.__exit__.assert_called_once()

    def test_missing_engine_fallback_and_required_engine_error(self):
        with patch.object(LocalEngine, 'available', False):
            self.assertTrue(check('They is ready.'))
            with self.assertRaisesRegex(ValueError, 'offline_grammar_checker.setup'):
                check('A mispelled word.', engine='languagetool')
        with self.assertRaisesRegex(ValueError, 'engine must be'):
            check('Text.', engine='cloud')

    def test_cli_reports_no_spelling_in_fallback_and_requires_engine(self):
        for mode, expected in (('auto', 0), ('languagetool', 2)):
            with self.subTest(mode=mode), patch.object(LocalEngine, 'available', False), \
                    patch('sys.stdin', io.StringIO('A mispelled word.')), \
                    contextlib.redirect_stdout(io.StringIO()) as output, \
                    contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(main(['--engine', mode, '--json', '-']), expected)
                self.assertIn('offline_grammar_checker.setup', errors.getvalue())
                if mode == 'auto':
                    self.assertEqual(json.loads(output.getvalue()), {'-': []})

    def test_cli_reuses_engine_for_multiple_files_and_passes_language(self):
        with patch('offline_grammar_checker.cli.LocalEngine', autospec=True) as factory, \
                patch('offline_grammar_checker.cli.Path.read_text', return_value='mispelled'), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            engine = factory.return_value.__enter__.return_value
            engine.available = True
            engine.check.return_value = ([{'category': 'spelling'}], 1)
            self.assertEqual(main(['--language', 'en-GB', '--accept-word', 'FBSDetector', '--json', 'a.txt', 'b.txt']), 1)
            self.assertEqual(engine.check.call_count, 2)
            self.assertEqual(set(json.loads(output.getvalue())), {'a.txt', 'b.txt'})
            self.assertEqual(engine.check.call_args.kwargs['language'], 'en-GB')
            self.assertEqual(engine.check.call_args.kwargs['dictionary_words'], ['FBSDetector'])
            factory.return_value.__exit__.assert_called_once()
