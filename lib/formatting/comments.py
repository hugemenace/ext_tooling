# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import io
import re
import tokenize

from dataclasses import dataclass

from .headers import banner_end
from .shared import FIRST_LINE, LINE_LIMIT, Problem, StepResult, unchanged


PREFIX = "#"
MARKER = "# "

# A code span in backticks counts as one word, so wrapping never splits it.
WORD = re.compile(r"(?:`[^`]*`|\S)+")

# Indented text, list items and tool directives are formatted by hand, so their lines are not rewrapped.
LAID_OUT = re.compile(r"\s|[-*] |\d+[.)] |(?:pyright|type|noqa|fmt|ruff):")


@dataclass(frozen=True)
class _Comment:
    indent: str
    words: list[str]


def format_comments(source: str) -> StepResult:
    lines = source.splitlines(keepends=True)

    try:
        comments = _prose_comments(source, lines)
    except (SyntaxError, tokenize.TokenError) as error:
        line = error.lineno if isinstance(error, SyntaxError) else FIRST_LINE

        return unchanged(source, Problem(line or FIRST_LINE, f"Can't parse: {error}"))

    output: list[str] = []
    number = FIRST_LINE

    while number < len(lines) + FIRST_LINE:
        first = comments.get(number)

        if first is None:
            output.append(lines[number - 1])
            number += 1
            continue

        words: list[str] = []

        while number in comments and comments[number].indent == first.indent:
            words.extend(comments[number].words)
            number += 1

        width = LINE_LIMIT - len(first.indent) - len(MARKER)
        output.extend(f"{first.indent}{MARKER}{line}\n" for line in _balance(words, width))

    return StepResult("".join(output))


def _prose_comments(source: str, lines: list[str]) -> dict[int, _Comment]:
    banner = _banner_length(lines)
    comments: dict[int, _Comment] = {}

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        row, column = token.start

        if token.type != tokenize.COMMENT or row <= banner:
            continue

        indent = lines[row - 1][:column]

        if indent.strip() or not _is_prose(token.string):
            continue

        comments[row] = _Comment(indent, WORD.findall(token.string.removeprefix(MARKER)))

    return comments


def _banner_length(lines: list[str]) -> int:
    start = 1 if lines and lines[0].startswith("#!") else 0
    end = banner_end(lines[start:], PREFIX)

    return 0 if end is None else start + end + 1


def _is_prose(comment: str) -> bool:
    text = comment.removeprefix(MARKER)

    return comment.startswith(MARKER) and text.strip() != "" and LAID_OUT.match(text) is None


# This finds the fewest lines that the words fit on, then the narrowest width that
# still fits them on that many lines. The narrowest width keeps the line lengths
# as even as possible, so the last line is never much shorter than the others.
def _balance(words: list[str], width: int) -> list[str]:
    count = len(_fill(words, width))
    low = max(len(word) for word in words)
    high = max(width, low)

    while low < high:
        middle = (low + high) // 2

        if len(_fill(words, middle)) <= count:
            high = middle
        else:
            low = middle + 1

    return _fill(words, low)


def _fill(words: list[str], width: int) -> list[str]:
    lines = [words[0]]

    for word in words[1:]:
        if len(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)

    return lines
