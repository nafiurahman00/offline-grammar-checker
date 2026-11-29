"""Custom spelling vocabulary supplied by the caller; never suppress grammar."""


def normalize_words(words):
    if not isinstance(words, (list, tuple, set, frozenset)) or not all(
        isinstance(word, str) and word and not any(char.isspace() for char in word)
        for word in words
    ):
        raise ValueError('dictionary_words must be a list of nonempty words without whitespace')
    return frozenset(word.casefold() for word in words)
