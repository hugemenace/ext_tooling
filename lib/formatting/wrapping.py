#
#     ▗ ▐▖  ▂▏  ▃▅ ▄▇▛▀▔
#    ▕█▁█▏▟▘▓▌▗▓▀▁ █▙▅▏
#    ▟█▜▓▕█▕█▘▓▘▝▒▏█▒▃▄▖ ▂           ▁  ▂▂▃▅▆▇▛
#    ▟▌▟▌▕█▓▀ ▜▅▆▛ ▀▀▔▔ ▟▓▏  ▅▅   ▄▇█▓▀▐██▛▀▀▔
#    ▔▏▓▘▕▃   ▁▂▂▄▄ ▃  ▗█▛  ▟█▓ ▕██▀▔  ▓█▂▃▖
#   ▗▆▖  ▓█▏▗▇█▒▛▀▔▐█▙ ▟▓▏ ▟█▜█▂▟█▏    ██▀▀▔
#   ███▏▟██▏▟█▒▂▂  ▓██▌█▛▗▆███▒▛▜█▄▂▂▃▃█▙▄▄▄▄▏
#  ▗██▒▓███▏██▓▛▘ ▕█████▌▐█▀▔▐█▙ ▀▜▓▛▀▔▀▀▀▀▔▔
#  ▟█▘██▛▓█▏█▙▂▂▃▃▕██░██▏▝▘  ▕██
#  █▌ ▝▘ ██▏▜▛▛▀▀▔ ▔▔ ▐█▏
#  ▝▏    ▜█▖
#        ▝█▏
#
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import io
import ast
import tokenize

from itertools import pairwise
from collections import defaultdict
from collections.abc import Iterable, Iterator

from .shared import INDENT, FIRST_LINE, LINE_LIMIT, Problem, StepResult, unchanged


OPENING_BRACKETS = {"(", "[", "{"}
CLOSING_BRACKETS = {")", "]", "}"}

# Python 3.12 added the f-string tokens and 3.14 the t-string tokens, so each is only looked up where it exists.
STRING_STARTS = {getattr(tokenize, name) for name in ("FSTRING_START", "TSTRING_START") if hasattr(tokenize, name)}
STRING_ENDS = {getattr(tokenize, name) for name in ("FSTRING_END", "TSTRING_END") if hasattr(tokenize, name)}

LOGIC_KEYWORDS = {"and", "or"}
CONDITIONAL_KEYWORDS = {"if", "else"}

LAYOUT_TOKENS = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}

# Each wrapped line is held as its indent depth, relative to the line it came from, and its text.
Wrapped = list[tuple[int, str]]


def format_wrapping(source: str) -> StepResult:
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return unchanged(source, Problem(error.lineno or FIRST_LINE, f"Can't parse: {error.msg}"))

    expected = ast.dump(tree)
    lines = source.split("\n")
    tokens_by_line = _tokens_by_line(source)

    # Lines are wrapped from the bottom up, so that the line numbers of the lines still to wrap stay the same.
    for number in reversed(range(FIRST_LINE, len(lines) + 1)):
        line = lines[number - 1]

        if len(line) <= LINE_LIMIT or number not in tokens_by_line:
            continue

        for trailing_commas in (True, False):
            wrapped = _wrap_line(line, tokens_by_line[number], trailing_commas)

            if wrapped is None:
                break

            candidate = lines[:number - 1] + wrapped + lines[number:]

            if _same_code("\n".join(candidate), expected):
                lines = candidate
                break

    return StepResult("\n".join(lines))


# Only a line whose tokens all start and end on it, with its brackets balanced, can be wrapped on its own. A
# line inside a multi-line string, or a line that continues a bracket opened on an earlier line, is left out.
def _tokens_by_line(source: str) -> dict[int, list[tokenize.TokenInfo]]:
    by_line: defaultdict[int, list[tokenize.TokenInfo]] = defaultdict(list)
    spanning: set[int] = set()

    for token in _whole_strings(tokenize.generate_tokens(io.StringIO(source).readline)):
        if token.type in LAYOUT_TOKENS:
            continue

        if token.start[0] != token.end[0]:
            spanning.update(range(token.start[0], token.end[0] + 1))

        by_line[token.start[0]].append(token)

    return {
        number: tokens
        for number, tokens in by_line.items()
        if number not in spanning and _is_balanced(tokens)
    }


# From Python 3.12, an f-string is tokenized in parts, and the braces of its replacement fields are bracket
# tokens. Each f-string or t-string is merged back into one token, so that a line is never split inside one.
def _whole_strings(tokens: Iterable[tokenize.TokenInfo]) -> Iterator[tokenize.TokenInfo]:
    depth = 0
    start: tokenize.TokenInfo | None = None

    for token in tokens:
        if token.type in STRING_STARTS:
            depth += 1
            start = start or token
        elif token.type in STRING_ENDS:
            depth -= 1

            if depth == 0:
                assert start is not None
                yield tokenize.TokenInfo(tokenize.STRING, "", start.start, token.end, start.line)
                start = None
        elif depth == 0:
            yield token


def _is_balanced(tokens: list[tokenize.TokenInfo]) -> bool:
    depth = 0

    for token in tokens:
        if token.type == tokenize.OP and token.string in OPENING_BRACKETS:
            depth += 1
        elif token.type == tokenize.OP and token.string in CLOSING_BRACKETS:
            depth -= 1

            if depth < 0:
                return False

    return depth == 0


def _wrap_line(line: str, tokens: list[tokenize.TokenInfo], trailing_commas: bool) -> list[str] | None:
    comment = ""

    if tokens[-1].type == tokenize.COMMENT:
        comment = "  " + tokens[-1].string
        tokens = tokens[:-1]

    if not tokens:
        return None

    indent = line[:len(line) - len(line.lstrip())]
    wrapped = _wrap(line, tokens, len(indent), "", trailing_commas)

    if wrapped is None or len(wrapped) == 1:
        return None

    # A trailing comment is kept on the first line. A directive such as `# pyright: ignore`
    # there still covers an error in the call's name, but not one in its arguments.
    first_depth, first_text = wrapped[0]
    wrapped[0] = (first_depth, first_text + comment)

    return [indent + INDENT * depth + text for depth, text in wrapped]


# Of the bracket pairs at the top level whose opening and closing lines both fit, the one holding the most
# text is split, so that a function's parameters are split rather than its return annotation. Its contents
# fill each line at one more indent, and an item too long for a line of its own is wrapped the same way.
def _wrap(
    line: str, tokens: list[tokenize.TokenInfo], width: int, suffix: str, trailing_commas: bool
) -> Wrapped | None:
    text = _text(line, tokens) + suffix

    if width + len(text) <= LINE_LIMIT:
        return [(0, text)]

    candidates: list[tuple[int, int, int]] = []

    for opening, closing in _top_level_pairs(tokens):
        head = _text(line, tokens[:opening + 1])
        tail = _text(line, tokens[closing:]) + suffix

        if closing == opening + 1 or width + len(head) > LINE_LIMIT or width + len(tail) > LINE_LIMIT:
            continue

        if _has_logic(tokens[:opening]) or _has_logic(tokens[closing + 1:]):
            continue

        content = tokens[closing].start[1] - tokens[opening].end[1]
        candidates.append((content, opening, closing))

    if not candidates:
        return None

    _content, opening, closing = max(candidates)
    body = _fill(line, _items(tokens[opening + 1:closing]), width + len(INDENT), trailing_commas)

    if body is None:
        return None

    head = _text(line, tokens[:opening + 1])
    tail = _text(line, tokens[closing:]) + suffix

    return [(0, head), *((depth + 1, item) for depth, item in body), (0, tail)]


def _fill(
    line: str, items: list[list[tokenize.TokenInfo]], width: int, trailing_commas: bool
) -> Wrapped | None:
    filled: Wrapped = []
    current = ""

    for index, item in enumerate(items):
        clauses = _clauses(item)
        last = index == len(items) - 1
        separator = "," if (trailing_commas and clauses is None) or not last else ""
        piece = _text(line, item) + separator

        if current and width + len(current) + 1 + len(piece) <= LINE_LIMIT:
            current += " " + piece
            continue

        if current:
            filled.append((0, current))
            current = ""

        if width + len(piece) <= LINE_LIMIT:
            current = piece
            continue

        if clauses is None:
            wrapped = _wrap(line, item, width, separator, trailing_commas)
        else:
            wrapped = _wrap_clauses(line, clauses, width, separator, trailing_commas)

        if wrapped is None:
            return None

        filled.extend(wrapped)

    if current:
        filled.append((0, current))

    return filled


# A comprehension too long for one line puts each `for` and `if` clause on a line of its own. Only an `if`
# after the first `for` starts a clause, since an `if` before it belongs to a conditional expression.
def _clauses(tokens: list[tokenize.TokenInfo]) -> list[list[tokenize.TokenInfo]] | None:
    starts: list[int] = []
    depth = 0

    for index, token in enumerate(tokens):
        if token.type == tokenize.OP and token.string in OPENING_BRACKETS:
            depth += 1
        elif token.type == tokenize.OP and token.string in CLOSING_BRACKETS:
            depth -= 1
        elif depth == 0 and token.type == tokenize.NAME and index > 0:
            after_async = tokens[index - 1].string == "async"

            if token.string == "async" or (token.string == "for" and not after_async):
                starts.append(index)
            elif token.string == "if" and starts:
                starts.append(index)

    if not starts:
        return None

    bounds = [0, *starts, len(tokens)]

    return [tokens[start:end] for start, end in pairwise(bounds)]


def _wrap_clauses(
    line: str, clauses: list[list[tokenize.TokenInfo]], width: int, suffix: str, trailing_commas: bool
) -> Wrapped | None:
    wrapped: Wrapped = []

    for index, clause in enumerate(clauses):
        clause_suffix = suffix if index == len(clauses) - 1 else ""
        clause_lines = _wrap(line, clause, width, clause_suffix, trailing_commas)

        if clause_lines is None:
            return None

        wrapped.extend(clause_lines)

    return wrapped


# Splitting one bracket in a chain of `and`, `or` or a conditional expression
# leaves the rest of the chain on long lines, so such a line is left for a person
# to wrap in parentheses. An `if` that opens the line is a statement or a clause.
def _has_logic(tokens: list[tokenize.TokenInfo]) -> bool:
    depth = 0

    for index, token in enumerate(tokens):
        if token.type == tokenize.OP and token.string in OPENING_BRACKETS:
            depth += 1
        elif token.type == tokenize.OP and token.string in CLOSING_BRACKETS:
            depth -= 1
        elif depth == 0 and token.type == tokenize.NAME:
            if token.string in LOGIC_KEYWORDS or (token.string in CONDITIONAL_KEYWORDS and index > 0):
                return True

    return False


def _top_level_pairs(tokens: list[tokenize.TokenInfo]) -> list[tuple[int, int]]:
    pairs: list[tuple[int, int]] = []
    depth = 0
    opening = 0

    for index, token in enumerate(tokens):
        if token.type != tokenize.OP:
            continue

        if token.string in OPENING_BRACKETS:
            if depth == 0:
                opening = index

            depth += 1
        elif token.string in CLOSING_BRACKETS:
            depth -= 1

            if depth == 0:
                pairs.append((opening, index))

    return pairs


def _items(tokens: list[tokenize.TokenInfo]) -> list[list[tokenize.TokenInfo]]:
    items: list[list[tokenize.TokenInfo]] = [[]]
    depth = 0

    for token in tokens:
        if token.type == tokenize.OP and token.string in OPENING_BRACKETS:
            depth += 1
        elif token.type == tokenize.OP and token.string in CLOSING_BRACKETS:
            depth -= 1

        if depth == 0 and token.type == tokenize.OP and token.string == ",":
            items.append([])
        else:
            items[-1].append(token)

    return [item for item in items if item]


def _text(line: str, tokens: list[tokenize.TokenInfo]) -> str:
    return line[tokens[0].start[1]:tokens[-1].end[1]]


# The wrapped source must parse to the same tree. A trailing comma would turn a single item in grouping
# parentheses or a subscript into a tuple, and is a syntax error after a bare generator expression.
def _same_code(source: str, expected: str) -> bool:
    try:
        return ast.dump(ast.parse(source)) == expected
    except SyntaxError:
        return False
