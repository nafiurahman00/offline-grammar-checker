import json
import subprocess
import sys
import unittest

from offline_grammar_checker.checker import check
from offline_grammar_checker.checker import MAX_TEXT_LENGTH
from offline_grammar_checker.latex import mask_latex


class CheckerTests(unittest.TestCase):
    def test_rules_and_safe_fixes(self):
        cases = (
            ("The the method works.", "The method works."),
            ("I is ready.", "I am ready."),
            ("They is ready.", "They are ready."),
            ("She are ready.", "She is ready."),
            ("This are ready.", "This is ready."),
            ("These is ready.", "These are ready."),
            ("It have worked.", "It has worked."),
            ("We has worked.", "We have worked."),
            ("We should of done this.", "We should have done this."),
            ("Each method are useful.", "Each method is useful."),
            ("An university has a algorithm.", "A university has an algorithm."),
            ("A hour later, it was more better.", "An hour later, it was better."),
            ("It is the most best result.", "It is the best result."),
            ("THEY IS READY.", "THEY ARE READY."),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                issues = check(source)
                self.assertTrue(issues)
                # Apply UTF-16 edits backwards, as a browser would.
                encoded = source.encode("utf-16-le")
                for issue in reversed(issues):
                    start, end = issue["offset"] * 2, (issue["offset"] + issue["length"]) * 2
                    self.assertEqual(encoded[start:end].decode("utf-16-le"), issue["text"])
                    encoded = encoded[:start] + issue["replacements"][0].encode("utf-16-le") + encoded[end:]
                self.assertEqual(encoded.decode("utf-16-le"), expected)

    def test_grammatical_prose(self):
        for source in (
            "Methods that are useful. She had had enough. I know that that works.",
            "We do do this. An hour and a university. A European user.",
            "An algorithm is useful. Each method is checked. They have results.",
            "We could of course test this. A unique case with an honest user.",
        ):
            self.assertEqual(check(source), [], source)

    def test_pronoun_that_is_not_the_subject(self):
        for source in (
            "Each of these is described below. One of those is enough. Support for these is limited.",
            "Results for each model are shown in Figure 3. Scores across every method are close.",
            "Does it have a license? Could it have been avoided? Did he have access? Doesn’t it have one?",
            "Table I is small. In Phase I we test. Phase I has two steps. Type I is rare.",
            "Users who tried it are satisfied. Projects doing this are small. Questions about it are welcome.",
            "The best option for you is clear. Tools that support it have improved.",
        ):
            self.assertEqual(check(source), [], source)

    def test_subject_pronoun_after_context_words(self):
        for source in ("We found that it are wrong.", "Because these is new, it have to wait.",
                       "And I is here.", "Then I has it.", "When each method are run, they fail.",
                       "We plan a analysis."):
            with self.subTest(source=source):
                self.assertTrue(check(source))

    def test_no_edits_to_opaque_tex(self):
        fragments = (
            r"$they is$", r"$$they is$$", r"\(they is\)", r"\[they is\]",
            r"\cite[they is]{the the}", r"\ref{they is}", r"\label{the the}",
            r"\url{https://example.com/they is}", r"\includegraphics[the the]{they is}",
            r"\custom{they is}", r"\newcommand{\foo}[1]{they is #1}",
            r"\newcommand\foo[1]{they is #1}", r"\def\foo#1{they is #1}",
            r"\verb|they is|", r"\verb*+they is+", "% they is\n",
        )
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertEqual(check(fragment), [])
                self.assertEqual(len(mask_latex(fragment)), len(fragment))

    def test_environments(self):
        for env in ("equation", "align*", "verbatim", "minted", "lstlisting", "tabular", "tikzpicture", "comment"):
            text = "\\begin{" + env + "}\nThey is wrong.\n\\end{" + env + "}\nThey is checked."
            issues = check(text)
            self.assertEqual(len(issues), 1, text)
            self.assertEqual(issues[0]["start"], {"line": 3, "ch": 5})

    def test_transparent_tex(self):
        for text in (r"\section{They is ready}", r"\emph{They is ready}",
                     r"\textbf{They \textit{is} ready}", r"\footnote{They is ready}",
                     r"\href{https://example.test/they is}{They is ready}",
                     r"\textcolor{they is}{They is ready}", r"\caption[they is]{They is ready}"):
            issues = check(text)
            self.assertEqual(len(issues), 1, text)
            self.assertEqual(issues[0]["text"], "is")

    def test_no_replacement_crosses_tex_syntax(self):
        for text in (r"the \emph{the} method", "the % comment\nthe method", r"the~the method"):
            self.assertEqual(check(text), [], text)

    def test_opaque_boundaries(self):
        for text in (r"They $x$ is", r"the \cite{x} the", r"They \custom{anything} is"):
            self.assertEqual(check(text), [])

    def test_unfinished_tex(self):
        for text in (r"$ They is", r"\(They is", r"\cite{They is", r"\begin{align} They is", r"\newcommand{\foo}{They is"):
            self.assertEqual(check(text), [])

    def test_unicode_crlf_positions(self):
        source = "😀 They is ready.\r\né😀 She are ready."
        first, second = check(source)
        self.assertEqual((first["offset"], first["length"]), (8, 2))
        self.assertEqual(first["start"], {"line": 0, "ch": 8})
        self.assertEqual(second["start"], {"line": 1, "ch": 8})
        self.assertEqual(second["end"], {"line": 1, "ch": 11})

    def test_plain_text(self):
        self.assertEqual(check("% They is ready."), [])
        self.assertEqual(len(check("% They is ready.", format="plain")), 1)

    def test_ignore_and_validation(self):
        self.assertEqual(check("They is ready.", ignored_rules=["PLURAL_PRONOUN_AGREEMENT"]), [])
        for text, kwargs in ((None, {}), ("x" * (MAX_TEXT_LENGTH + 1), {}), ("hi", {"language": "fr"}),
                             ("hi", {"format": "html"}), ("hi", {"ignored_rules": "bad"}),
                             ("hi", {"ignored_rules": ["NOT_A_RULE"]})):
            with self.assertRaises(ValueError):
                check(text, **kwargs)

    def test_cli(self):
        result = subprocess.run([sys.executable, "-m", "offline_grammar_checker", "--engine", "builtin", "--json", "-"],
                                input="They is ready.", capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["-"][0]["text"], "is")
        result = subprocess.run([sys.executable, "-m", "offline_grammar_checker", "--engine", "builtin", "-"],
                                input="They are ready.", capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
