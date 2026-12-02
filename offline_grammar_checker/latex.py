"""Conservative prose masking, with one output character per source character.

This is not a TeX interpreter. Unknown macros and their arguments are opaque;
common prose commands are transparent. A barrier stops rules joining prose across
math, references or other opaque content. Newlines are retained for source mapping.
"""

import re
import unicodedata

BARRIER = "\ufffc"
# Accents and letters are shown as one Unicode character so they do not split
# a word: Schr\"odinger is checked as Schr\u00f6dinger, not as "Schr" and "odinger".
ACCENTS = {"`": "\u0300", "'": "\u0301", "^": "\u0302", "~": "\u0303", "=": "\u0304", "u": "\u0306",
           ".": "\u0307", '"': "\u0308", "r": "\u030a", "H": "\u030b", "v": "\u030c", "d": "\u0323",
           "c": "\u0327", "k": "\u0328", "b": "\u0331"}
SPECIAL_LETTERS = {"o": "\u00f8", "O": "\u00d8", "l": "\u0142", "L": "\u0141", "ss": "\u00df", "ae": "\u00e6", "AE": "\u00c6",
                   "oe": "\u0153", "OE": "\u0152", "aa": "\u00e5", "AA": "\u00c5"}
TEXT_COMMANDS = frozenset("""
text textbf textit texttt textrm textsf textsl textsc textup textnormal emph
underline mbox fbox footnote footnotetext marginpar caption captionof
section subsection subsubsection paragraph subparagraph chapter part title
thanks texorpdfstring MakeUppercase MakeLowercase
""".split())
OPAQUE_ENVIRONMENTS = frozenset("""
equation equation* align align* alignat alignat* aligned alignedat gather gather*
gathered multline multline* displaymath math eqnarray eqnarray* flalign flalign*
split cases matrix pmatrix bmatrix Bmatrix vmatrix Vmatrix array
verbatim verbatim* Verbatim BVerbatim LVerbatim lstlisting minted comment
tikzpicture picture tabular tabular* tabularx longtable thebibliography filecontents
filecontents*
""".split())
DEFINITIONS = frozenset("""
newcommand renewcommand providecommand DeclareRobustCommand newenvironment
renewenvironment DeclareMathOperator newtheorem newlength newcounter newif
def gdef edef xdef let
""".split())
COMMAND = re.compile(r"\\([A-Za-z@]+\*?|.)", re.DOTALL)


def mask_latex(source):
    """Return prose at its original Python character offsets; mask syntax safely."""
    out = list(source)
    n = len(source)

    def hide(start, end, barrier=False):
        for k in range(start, end):
            if source[k] not in "\r\n":
                out[k] = " "
        if barrier and start < end:
            out[start] = BARRIER

    def whitespace(i):
        while i < n and source[i].isspace():
            i += 1
        return i

    def group_end(i, opening="{", closing="}"):
        depth = 1
        j = i + 1
        while j < n:
            if source[j] == "\\":
                j += 2
                continue
            if source[j] == "%":
                end = source.find("\n", j)
                j = n if end < 0 else end + 1
                continue
            if source[j] == opening:
                depth += 1
            elif source[j] == closing:
                depth -= 1
                if not depth:
                    return j + 1
            j += 1
        return n  # unfinished argument: fail closed while the user is typing

    def arguments(i, required=True):
        while True:
            j = whitespace(i)
            if j < n and source[j] == "[":
                end = group_end(j, "[", "]")
            elif required and j < n and source[j] == "{":
                end = group_end(j)
            else:
                return i
            hide(i, end)
            i = end

    def letter(i, end, name):
        """Show an accent or special letter command as one character; return its end."""
        stop, shown = end, ""
        if name in SPECIAL_LETTERS:
            if source.startswith("{}", end):
                stop, shown = end + 2, SPECIAL_LETTERS[name]
            # TeX drops a space after "\ss", but a masked space would still show.
            elif end == n or not source[end].isspace():
                shown = SPECIAL_LETTERS[name]
        else:
            braced = source.startswith("{", end)
            stop = group_end(end) if braced else end + 1
            base = source[end + 1:stop - 1] if braced else source[end:stop]
            base = {"\\i": "i", "\\j": "j"}.get(base, base)
            if base.isalpha():
                shown = unicodedata.normalize("NFC", base + ACCENTS[name])
        if len(shown) != 1:
            end = arguments(end)
            hide(i, end, True)
            return end
        hide(i, stop)
        out[i] = shown
        return stop

    def delimited(i, delimiter):
        j = i
        while j < n:
            if source.startswith(delimiter, j):
                return j + len(delimiter)
            if source[j] == "%":
                end = source.find("\n", j)
                j = n if end < 0 else end + 1
            elif source[j] == "\\":
                j += 2
            else:
                j += 1
        return n

    i = 0
    while i < n:
        c = source[i]
        if c == "%":
            end = source.find("\n", i)
            end = n if end < 0 else end
            hide(i, end)
            i = end
        elif c == "$":
            delimiter = "$$" if source.startswith("$$", i) else "$"
            end = delimited(i + len(delimiter), delimiter)
            hide(i, end, True)
            i = end
        elif c == "\\":
            match = COMMAND.match(source, i)
            if not match:
                hide(i, n, True)
                break
            name = match[1].rstrip("*")
            end = match.end()
            if name in ("(", "["):
                end = delimited(end, "\\)" if name == "(" else "\\]")
                hide(i, end, True)
            elif name == "verb":
                if end < n and source[end] not in "\r\n":
                    close = source.find(source[end], end + 1)
                    line = source.find("\n", end)
                    end = close + 1 if close >= 0 and (line < 0 or close < line) else (line if line >= 0 else n)
                hide(i, end, True)
            elif name in ACCENTS or name in SPECIAL_LETTERS:
                end = letter(i, end, name)
            elif name == "-":
                hide(i, end)  # optional hyphen inside a word
            elif name in ("begin", "end"):
                j = whitespace(end)
                if j < n and source[j] == "{":
                    end = group_end(j)
                    env = source[j + 1:end - 1]
                    if name == "begin" and env in OPAQUE_ENVIRONMENTS:
                        close = source.find("\\end{" + env + "}", end)
                        end = n if close < 0 else close + len(env) + 6
                        hide(i, end, True)
                    else:
                        hide(i, end, True)
                        end = arguments(end, required=False)
                else:
                    hide(i, end, True)
            elif name in DEFINITIONS:
                j = whitespace(end)
                if j < n and source[j] == "\\":
                    macro = COMMAND.match(source, j)
                    end = macro.end() if macro else j + 1
                if name in ("def", "gdef", "edef", "xdef"):
                    while end < n and source[end] != "{":
                        end += 1
                end = arguments(end)
                hide(i, end, True)
            elif name in TEXT_COMMANDS or name in ("href", "textcolor", "colorbox"):
                hide(i, end)
                end = arguments(end, required=False)
                # Commands with a non-prose first argument and prose second argument.
                if name in ("href", "textcolor", "colorbox", "captionof"):
                    j = whitespace(end)
                    if j < n and source[j] == "{":
                        end = group_end(j)
                        hide(j, end)
                # Leave required prose arguments to the scanner, including nested commands.
            elif name in ("item", "noindent", "par", "newline", "linebreak"):
                hide(i, end, True)
                end = arguments(end, required=False)
            else:
                end = arguments(end)
                hide(i, end, True)
            i = end
        elif c in "{}~":
            out[i] = " "
            i += 1
        else:
            i += 1
    return "".join(out)
