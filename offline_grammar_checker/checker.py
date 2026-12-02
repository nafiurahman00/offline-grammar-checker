"""Small, inspectable English rules with safe LaTeX source ranges.

These deliberately narrow checks are a starting point, not a full linguistic
parser or a spelling dictionary. Rules only suggest edits to untouched prose.
"""

import bisect
import re
from dataclasses import dataclass

from .latex import mask_latex
from .dictionary import normalize_words

MAX_TEXT_LENGTH = 200_000

# Context words that show the pronoun is not the subject of the following verb.
PREPOSITIONS = r"about|across|at|between|by|for|from|in|into|like|of|on|over|per|through|to|under|with|within|without"
# "each of these is", "projects doing this are", "users who tried it are"
OBJECT = PREPOSITIONS + r"|[a-z]+ing|(?:who|which|that)[ \t\r\n]+[a-z]+"
# Questions and modal phrases: "does it have", "could it have been"
AUXILIARY = r"do|does|did|can|could|may|might|must|shall|should|will|would|let|make|makes|made|[a-z]+n[’']t"
# Roman numerals: "Table I is", "Phase I has"
NUMBERED = r"(?-i:Appendix|Category|Chapter|Class|Experiment|Figure|Grade|Group|Level|Part|Phase|Section|Stage|Step|Study|Table|Type|Volume|War)"


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: str
    message: str
    replacement: str
    group: str = "error"
    not_after: str = ""


RULES = (
    Rule("REPEATED_WORD", r"\b(?P<word>[A-Za-z]+)(?P<error>[ \t\r\n]+(?P=word))\b",
         "Repeated word.", ""),
    Rule("I_AGREEMENT", r"\bI[ \t]+(?P<error>is|are)\b", "Use ‘am’ with ‘I’.", "am", not_after=NUMBERED),
    Rule("PLURAL_PRONOUN_AGREEMENT", r"\b(?:we|they|you)[ \t]+(?P<error>is)\b",
         "Use ‘are’ with this pronoun.", "are", not_after=OBJECT),
    Rule("SINGULAR_PRONOUN_AGREEMENT", r"\b(?:he|she|it)[ \t]+(?P<error>are)\b",
         "Use ‘is’ with this pronoun.", "is", not_after=OBJECT),
    Rule("DEMONSTRATIVE_AGREEMENT", r"\bthis[ \t]+(?P<error>are)\b",
         "Use ‘is’ after ‘this’ here.", "is", not_after=OBJECT),
    Rule("PLURAL_DEMONSTRATIVE_AGREEMENT", r"\b(?:these|those)[ \t]+(?P<error>is)\b",
         "Use ‘are’ after ‘these’ or ‘those’ here.", "are", not_after=OBJECT),
    Rule("HAVE_AGREEMENT", r"\b(?:he|she|it)[ \t]+(?P<error>have)\b",
         "Use ‘has’ with this pronoun.", "has", not_after=OBJECT + "|" + AUXILIARY),
    Rule("HAS_AGREEMENT", r"\b(?:I|we|they|you)[ \t]+(?P<error>has)\b",
         "Use ‘have’ with this pronoun.", "have", not_after=OBJECT + "|" + NUMBERED),
    Rule("MODAL_HAVE", r"\b(?:could|would|should|must|might)[ \t]+(?P<error>of)\b(?=[ \t]+(?:been|done|gone|seen|had|made|known|taken|written|said)\b)",
         "Use ‘have’ in this verb phrase.", "have"),
    Rule("EACH_EVERY_SINGULAR", r"\b(?:each|every)[ \t]+(?:method|system|model|result|experiment|example|sample|user|file)[ \t]+(?P<error>are)\b",
         "Use a singular verb after ‘each’ or ‘every’ here.", "is", not_after=PREPOSITIONS),
    Rule("AN_BEFORE_CONSONANT", r"\b(?P<error>an)(?=[ \t]+(?:method|system|model|result|study|paper|user|university|unique|unit|one|European)\b)",
         "Use ‘a’ before this consonant sound.", "a"),
    Rule("A_BEFORE_VOWEL", r"\b(?P<error>a)(?=[ \t]+(?:analysis|approach|algorithm|experiment|example|effect|error|event|issue|observation|option|output|hour|honest|honor|honour)\b)",
         "Use ‘an’ before this vowel sound.", "an"),
    Rule("REDUNDANT_COMPARATIVE", r"\b(?P<error>more[ \t]+better)\b",
         "Use ‘better’ without ‘more’.", "better"),
    Rule("REDUNDANT_SUPERLATIVE", r"\b(?P<error>most[ \t]+best)\b",
         "Use ‘best’ without ‘most’.", "best"),
)
COMPILED = tuple((rule, re.compile(rule.pattern, re.IGNORECASE),
                  re.compile(r"\b(?:" + rule.not_after + r")[ \t\r\n]+\Z", re.IGNORECASE) if rule.not_after else None)
                 for rule in RULES)
RULE_IDS = frozenset(rule.id for rule in RULES)
# Repetition is legitimate in these common constructions.
VALID_REPEATS = frozenset(("that", "had", "do"))


def check(text, *, ignored_rules=(), language="en-US", format="latex", dictionary_words=()):
    """Return JSON-compatible diagnostics; offsets/ch use JavaScript UTF-16 units.

    Lines and columns are zero based. No files are read, modified or uploaded.
    `format='plain'` bypasses TeX masking. Edits are always suggestions.
    """
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"text exceeds {MAX_TEXT_LENGTH} characters; check one file at a time")
    if language not in ("en-US", "en-GB"):
        raise ValueError("supported languages: en-US, en-GB")
    if format not in ("latex", "plain"):
        raise ValueError("format must be latex or plain")
    normalize_words(dictionary_words)
    if not isinstance(ignored_rules, (list, tuple, set, frozenset)) or not all(isinstance(r, str) for r in ignored_rules):
        raise ValueError("ignored_rules must be a list of rule IDs")
    unknown = set(ignored_rules) - RULE_IDS
    if unknown:
        raise ValueError("unknown rule IDs: " + ", ".join(sorted(unknown)))
    prose = mask_latex(text) if format == "latex" else text
    utf16 = [0]
    line_starts = [0]
    for i, c in enumerate(text):
        utf16.append(utf16[-1] + (2 if ord(c) > 0xFFFF else 1))
        if c == "\n":
            line_starts.append(i + 1)

    def position(i):
        line = bisect.bisect_right(line_starts, i) - 1
        return {"line": line, "ch": utf16[i] - utf16[line_starts[line]]}

    diagnostics = []
    for rule, pattern, context in COMPILED:
        if rule.id in ignored_rules:
            continue
        for match in pattern.finditer(prose):
            if rule.id == "REPEATED_WORD" and match["word"].lower() in VALID_REPEATS:
                continue
            if context and context.search(prose, max(0, match.start() - 40), match.start()):
                continue
            start, end = match.span(rule.group)
            original = text[start:end]
            # Never replace a range containing stripped commands, braces or comments.
            if original != prose[start:end]:
                continue
            replacement = rule.replacement
            if original.isupper() and len(original.strip()) > 1:
                replacement = replacement.upper()
            elif original[:1].isupper():
                replacement = replacement[:1].upper() + replacement[1:]
            diagnostics.append({
                "rule_id": rule.id, "message": rule.message, "severity": "warning",
                "category": "grammar",
                "offset": utf16[start], "length": utf16[end] - utf16[start],
                "start": position(start), "end": position(end), "text": original,
                "replacements": [replacement],
            })
    return sorted(diagnostics, key=lambda d: (d["offset"], d["rule_id"]))
