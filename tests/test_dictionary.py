import unittest

from offline_grammar_checker import check
from offline_grammar_checker.dictionary import normalize_words
from offline_grammar_checker.editor import check_request
from offline_grammar_checker.languagetool import LocalEngine


class DictionaryTests(unittest.TestCase):
    def test_word_normalization_and_validation(self):
        self.assertEqual(normalize_words(['FBSDetector', 'fbsdetector', 'Straße']), {'fbsdetector', 'strasse'})
        for words in (None, 'word', 3, [''], ['two words'], ['word\n'], [None], [4]):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, 'dictionary_words'):
                normalize_words(words)

    def test_dictionary_does_not_disable_starter_grammar(self):
        issues = check('They is ready.', engine='builtin', dictionary_words=['is'])
        self.assertEqual(issues[0]['text'], 'is')
        result = check_request({'text': 'They is ready.', 'dictionary_words': ['is']})
        self.assertEqual(result['diagnostics'][0]['text'], 'is')

    def test_invalid_dictionary_is_rejected_even_without_engine(self):
        for invoke in (
            lambda: check('Word.', engine='builtin', dictionary_words=['two words']),
            lambda: LocalEngine().check('Word.', dictionary_words=['two words']),
        ):
            with self.assertRaisesRegex(ValueError, 'dictionary_words'):
                invoke()


@unittest.skipUnless(LocalEngine().available, 'optional local LanguageTool installation is absent')
class RealDictionaryTests(unittest.TestCase):
    def test_only_accepted_spelling_is_suppressed_in_api_and_editor(self):
        source = 'They is mispelled. Anotherr word is mispelled.'
        with LocalEngine() as engine:
            original, _ = engine.check(source, format='plain')
            self.assertEqual(len([issue for issue in original if issue['text'] == 'mispelled']), 2)
            response = check_request({'text': source, 'format': 'plain', 'dictionary_words': ['MISPELLED']}, engine)
            issues = response['diagnostics']
            self.assertFalse(any(issue['category'] == 'spelling' and issue['text'] == 'mispelled' for issue in issues))
            self.assertTrue(any(issue['category'] == 'spelling' and issue['text'] == 'Anotherr' for issue in issues))
            self.assertTrue(any(issue['category'] == 'grammar' for issue in issues))
            # Vocabulary belongs to each call/project, never the Java process.
            restored, _ = engine.check(source, format='plain')
            self.assertTrue(any(issue['text'] == 'mispelled' for issue in restored))
            grammar, _ = engine.check('They is ready.', dictionary_words=['is'], format='plain')
            self.assertTrue(any(issue['category'] == 'grammar' for issue in grammar))
            article, _ = engine.check('A example works.', dictionary_words=['A'], format='plain')
            self.assertTrue(any(issue['category'] == 'grammar' and 'An' in issue['replacements'] for issue in article))

    def test_public_api_forwards_custom_vocabulary(self):
        issues = check('A mispelled word.', engine='languagetool', dictionary_words=['mispelled'])
        self.assertFalse(any(issue['category'] == 'spelling' for issue in issues))
