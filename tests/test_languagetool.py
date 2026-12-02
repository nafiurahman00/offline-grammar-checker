import unittest

from offline_grammar_checker.languagetool import LocalEngine, SourceMap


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

    def test_accents_and_optional_hyphens_keep_words_whole(self):
        mapping = SourceMap(r'Schr\"odinger, na\"{\i}ve, Erd\H{o}s, Fran\c{c}ois, {\AA}ngstr\"om, Gau\ss{} and algo\-rithm')
        self.assertEqual(mapping.text, 'Schrödinger, naïve, Erdős, François, Ångström, Gauß and algorithm')
        # The checked word is not the source text, so no edit is offered.
        self.assertIsNone(mapping.diagnostic(self.match(mapping.text, 'Schrödinger', 'Schrodinger')))

    def test_unknown_offsets_are_not_edits(self):
        mapping = SourceMap('😀 example')
        self.assertIsNone(mapping.diagnostic({'offset': 1, 'length': 1}))
        self.assertIsNone(mapping.diagnostic({'offset': 500, 'length': 1}))
    def test_spelling_in_formatted_prose_preserves_unicode_positions(self):
        source = '😀\r\nA \\textbf{mispelled} word.'
        mapping = SourceMap(source)
        match = self.match(mapping.text, 'mispelled', 'misspelled')
        match['rule']['issueType'] = 'misspelling'
        match['rule']['category'] = {'id': 'TYPOS'}
        issue = mapping.diagnostic(match)
        self.assertEqual(issue['category'], 'spelling')
        self.assertEqual(issue['start'], {'line': 1, 'ch': 10})
        self.assertEqual(issue['replacements'], ['misspelled'])
        encoded = source.encode('utf-16-le')
        start, end = issue['offset'] * 2, (issue['offset'] + issue['length']) * 2
        self.assertEqual(encoded[start:end].decode('utf-16-le'), 'mispelled')
        fixed = (encoded[:start] + 'misspelled'.encode('utf-16-le') + encoded[end:]).decode('utf-16-le')
        self.assertEqual(fixed, '😀\r\nA \\textbf{misspelled} word.')

    def test_spelling_cannot_cross_markup(self):
        mapping = SourceMap(r'mis\emph{pelled}')
        match = self.match(mapping.text, 'mispelled', 'misspelled')
        match['rule']['issueType'] = 'misspelling'
        match['rule']['category'] = {'id': 'TYPOS'}
        self.assertIsNone(mapping.diagnostic(match))

    def test_article_usage_is_not_a_dictionary_spelling(self):
        mapping = SourceMap('A example works.')
        match = self.match(mapping.text, 'A', 'An')
        match['rule'].update(id='EN_A_VS_AN', issueType='misspelling', category={'id': 'MISC'})
        self.assertEqual(mapping.diagnostic(match)['category'], 'grammar')


@unittest.skipUnless(LocalEngine().available,
                     'optional local LanguageTool installation is absent')
class RealEngineTests(unittest.TestCase):
    def test_spelling_suggestions_exclusions_and_ignore(self):
        with LocalEngine() as engine:
            source = '😀 This is a \\textbf{mispelled} word. % mispelled\n' + r'$mispelled$ \cite{mispelled} \url{https://mispelled.test} \custom{mispelled}'
            issues, _ = engine.check(source)
            spelling = [issue for issue in issues if issue['category'] == 'spelling']
            self.assertEqual(len(spelling), 1)
            issue = spelling[0]
            self.assertEqual(issue['text'], 'mispelled')
            self.assertIn('misspelled', issue['replacements'])
            encoded = source.encode('utf-16-le')
            self.assertEqual(encoded[issue['offset'] * 2:(issue['offset'] + issue['length']) * 2].decode('utf-16-le'), 'mispelled')
            ignored, _ = engine.check(source, ignored_rules=[issue['rule_id']])
            self.assertFalse(any(item['category'] == 'spelling' for item in ignored))

    def test_spelling_respects_language(self):
        with LocalEngine() as engine:
            us, _ = engine.check('The colour is beautiful.', language='en-US', format='plain')
            uk, _ = engine.check('The colour is beautiful.', language='en-GB', format='plain')
            self.assertTrue(any(issue['text'] == 'colour' and 'color' in issue['replacements'] for issue in us))
            self.assertFalse(any(issue['category'] == 'spelling' for issue in uk))

    def test_accented_names_are_not_misspellings(self):
        with LocalEngine() as engine:
            issues, _ = engine.check(r'Schr\"odinger, G\"odel and Erd\H{o}s wrote a na\"ive algo\-rithm.')
            self.assertEqual(issues, [])

    def test_ignored_full_rule_does_not_reappear_as_starter_rule(self):
        with LocalEngine() as engine:
            source = 'A example works.'
            issues, _ = engine.check(source)
            article = next(issue for issue in issues if 'An' in issue['replacements'])
            self.assertTrue(article['rule_id'].startswith('LT:'))
            ignored, _ = engine.check(source, ignored_rules=[article['rule_id']])
            self.assertFalse(any('An' in issue['replacements'] for issue in ignored))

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
