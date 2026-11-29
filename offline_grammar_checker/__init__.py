"""Offline English grammar and spelling checks for LaTeX and plain text."""

from .checker import check as check_builtin

__all__ = ["check"]
__version__ = "0.2.0"


def check(text, *, ignored_rules=(), language='en-US', format='latex', engine='auto', dictionary_words=()):
    """Return suggestions using local LanguageTool, or starter grammar rules.

    Spelling requires LanguageTool and Java. Use engine='languagetool' to require
    them, or engine='builtin' for the dependency-free grammar rules alone.
    Checks never install or download an engine.
    """
    if engine not in ('auto', 'builtin', 'languagetool'):
        raise ValueError('engine must be auto, builtin or languagetool')
    if engine != 'builtin':
        from .languagetool import LocalEngine
        with LocalEngine() as local:
            if local.available or engine == 'languagetool':
                if not local.available:
                    raise ValueError('Local LanguageTool is not installed, or Java is missing. '
                                     'Run python -m offline_grammar_checker.setup after installing Java.')
                return local.check(text, ignored_rules=ignored_rules, language=language, format=format,
                                   dictionary_words=dictionary_words)[0]
    return check_builtin(text, ignored_rules=ignored_rules, language=language, format=format,
                         dictionary_words=dictionary_words)
