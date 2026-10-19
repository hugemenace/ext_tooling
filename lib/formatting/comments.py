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
from collections.abc import Iterator

from .headers import COMMENT_PREFIXES, banner_end
from .shared import FIRST_LINE, LINE_LIMIT, Problem, StepResult, unchanged


# A code span in backticks counts as one word, so wrapping never splits it.
WORD = re.compile(r"(?:`[^`]*`|\S)+")

# Indented text, list items and tool directives are formatted by hand, so their lines are not rewrapped.
LAID_OUT = re.compile(r"\s|[-*] |\d+[.)] |(?:pyright|type|noqa|fmt|ruff):")

# Rust's `///` and `//!` doc comments are wrapped apart from `//` comments and
# from each other. A line that starts with four or more slashes is not prose.
MARKERS = {"#": re.compile(r"#"), "//": re.compile(r"//[/!]?(?!/)")}

# Rust nests block comments, and Slang ends a block comment at the first `*/`, as C does.
NESTED_BLOCK_COMMENTS = {".rs"}

RAW_STRING = re.compile(r"[bc]?r(?P<hashes>#*)\"")
CHARACTER = re.compile(r"'(?:\\[^']+|[^'\\])'")


# `lead` is the indent and the marker, with the space after it.
# A block of comments continues while `lead` stays the same.
@dataclass(frozen=True)
class _Comment:
    lead: str
    words: list[str]


def format_comments(source: str, suffix: str) -> StepResult:
    lines = source.splitlines(keepends=True)

    try:
        comments = _prose_comments(source, lines, suffix)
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

        while number in comments and comments[number].lead == first.lead:
            words.extend(comments[number].words)
            number += 1

        output.extend(f"{first.lead}{line}\n" for line in _balance(words, LINE_LIMIT - len(first.lead)))

    return StepResult("".join(output))


def _prose_comments(source: str, lines: list[str], suffix: str) -> dict[int, _Comment]:
    prefix = COMMENT_PREFIXES[suffix]
    banner = _banner_length(lines, prefix)
    found = _python_comments(source, lines) if suffix == ".py" else _slash_comments(lines, suffix)
    comments: dict[int, _Comment] = {}

    for row, indent, comment in found:
        prose = _prose(indent, comment, MARKERS[prefix])

        if row > banner and prose is not None:
            comments[row] = prose

    return comments


def _python_comments(source: str, lines: list[str]) -> Iterator[tuple[int, str, str]]:
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        row, column = token.start

        if token.type != tokenize.COMMENT:
            continue

        indent = lines[row - 1][:column]

        if not indent.strip():
            yield row, indent, token.string


def _slash_comments(lines: list[str], suffix: str) -> Iterator[tuple[int, str, str]]:
    scanner = _Scanner(nested=suffix in NESTED_BLOCK_COMMENTS)

    for row, line in enumerate(lines, start=FIRST_LINE):
        text = line.lstrip()

        if scanner.in_code and text.startswith("//"):
            yield row, line[:len(line) - len(text)], text.rstrip()
        else:
            scanner.read(line)


def _banner_length(lines: list[str], prefix: str) -> int:
    start = 1 if lines and lines[0].startswith("#!") else 0
    end = banner_end(lines[start:], prefix)

    return 0 if end is None else start + end + 1


def _prose(indent: str, comment: str, marker: re.Pattern[str]) -> _Comment | None:
    match = marker.match(comment)

    if match is None:
        return None

    text = comment[match.end():]
    words = text.removeprefix(" ")

    if not text.startswith(" ") or not words.strip() or LAID_OUT.match(words) is not None:
        return None

    return _Comment(f"{indent}{match.group()} ", WORD.findall(words))


# A line that starts with `//` is a comment only if it is not inside a string or a block
# comment. So this tracks strings, raw strings, character literals and block comments. A
# Rust lifetime such as `'a` has no closing quote, so `CHARACTER` does not match it.
class _Scanner:
    def __init__(self, nested: bool) -> None:
        self.nested = nested
        self.depth = 0
        self.closing: str | None = None
        self.escapes = False

    @property
    def in_code(self) -> bool:
        return self.depth == 0 and self.closing is None

    def read(self, line: str) -> None:
        index = 0

        while index < len(line):
            if self.depth:
                index = self._read_block_comment(line, index)
            elif self.closing is not None:
                index = self._read_string(line, index, self.closing)
            elif line.startswith("//", index):
                return
            else:
                index = self._read_code(line, index)

    def _read_block_comment(self, line: str, index: int) -> int:
        if line.startswith("*/", index):
            self.depth -= 1

            return index + len("*/")

        if self.nested and line.startswith("/*", index):
            self.depth += 1

            return index + len("/*")

        return index + 1

    def _read_string(self, line: str, index: int, closing: str) -> int:
        # This skips the backslash and the character it escapes.
        if self.escapes and line[index] == "\\":
            return index + 2

        if line.startswith(closing, index):
            self.closing = None

            return index + len(closing)

        return index + 1

    def _read_code(self, line: str, index: int) -> int:
        if line.startswith("/*", index):
            self.depth = 1

            return index + len("/*")

        if (raw := RAW_STRING.match(line, index)) is not None:
            self.closing = '"' + raw.group("hashes")
            self.escapes = False

            return raw.end()

        if line[index] == '"':
            self.closing = '"'
            self.escapes = True

            return index + 1

        character = CHARACTER.match(line, index)

        return character.end() if character is not None else index + 1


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
