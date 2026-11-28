import shutil
import unittest

from offline_tex_grammar.languagetool import DEFAULT_HOME, LocalEngine, SourceMap


class SourceMappingTests(unittest.TestCase):
    def match(self, text, target, replacement):
        start = text.index(target)
        return {'offset': len(text[:start].encode('utf-16-le')) // 2,
                'length': len(target.encode('utf-16-le')) // 2, 'message': 'Test correction',
                'rule': {'id': 'TEST', 'issueType': 'grammar'}, 'replacements': [{'value': replacement}]}

    def test_formatted_prose_and_unicode(self):
        source = '😀 They \\textbf{is} ready.\r\nThe results shows improvement.'
        mapping = SourceMap(source)
        issue = mapping.diagnostic(self.match(mapping.text, 'is', 'are'))
        self.assertEqual(issue['start'], {'line': 0, 'ch': 16})
        self.assertEqual(issue['text'], 'is')
        self.assertEqual(issue['replacements'], ['are'])
        issue = mapping.diagnostic(self.match(mapping.text, 'shows', 'show'))
        self.assertEqual(issue['start'], {'line': 1, 'ch': 12})

    def test_replacement_cannot_remove_commands(self):
        mapping = SourceMap('the \\emph{the} method')
        self.assertIsNone(mapping.diagnostic(self.match(mapping.text, 'the the', 'the')))

    def test_opaque_text_is_excluded(self):
        mapping = SourceMap('Text $they is$ \\cite{they is} \\custom{they is} more text.')
        self.assertNotIn('they is', mapping.text)
        self.assertIn('more text', mapping.text)

    def test_unknown_offsets_and_spelling_are_not_edits(self):
        mapping = SourceMap('😀 example')
        self.assertIsNone(mapping.diagnostic({'offset': 1, 'length': 1}))
        self.assertIsNone(mapping.diagnostic({'offset': 500, 'length': 1}))
        match = self.match(mapping.text, 'example', 'example')
        match['rule']['issueType'] = 'misspelling'
        self.assertIsNone(mapping.diagnostic(match))


@unittest.skipUnless((DEFAULT_HOME / 'languagetool-server.jar').is_file() and shutil.which('java'),
                     'optional local LanguageTool installation is absent')
class RealEngineTests(unittest.TestCase):
    def test_broader_grammar_and_safe_tex_offsets(self):
        engine = LocalEngine()
        try:
            source = '\\textbf{The results shows a significant improvement.}'
            issues, words = engine.check(source)
            issue = next(issue for issue in issues if 'show' in issue['replacements'])
            self.assertEqual(issue['text'], 'shows')
            self.assertEqual(source[issue['offset']:issue['offset'] + issue['length']], 'shows')
            self.assertGreater(words, 4)
            ignored, _ = engine.check(source, ignored_rules=[issue['rule_id']])
            self.assertFalse(any(item['rule_id'] == issue['rule_id'] for item in ignored))
        finally:
            engine.close()
