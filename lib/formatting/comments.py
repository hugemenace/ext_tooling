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
import re
import tokenize

from dataclasses import dataclass
from collections.abc import Iterator

from .headers import COMMENT_PREFIXES, banner_end
from .shared import FIRST_LINE, LINE_LIMIT, Problem, StepResult, unchanged


# A code span in backticks counts as one word, so wrapping never splits it.
WORD = re.compile(r"(?:`[^`]*`|\S)+")

# Indented text, list items and tool directives are formatted by hand, so their lines are not rewrapped.
LAID_OUT = re.compile(r"\s|[-*] |\d+[.)] |(?:pyright|type|noqa|fmt|ruff):|@|eslint-|prettier-ignore")

# Rust's `///` and `//!` doc comments are wrapped apart from `//` comments and
# from each other. A line that starts with four or more slashes is not prose.
MARKERS = {"#": re.compile(r"#"), "//": re.compile(r"//[/!]?(?!/)")}

# In TypeScript and JavaScript, a line that starts with `///` is a compiler directive, not a doc comment.
SCRIPT_MARKER = re.compile(r"//(?!/)")

# TOML, YAML, `.npmrc`, TypeScript, `.mjs` and JSONC files have no
# banner, so their comment marker is not in `COMMENT_PREFIXES`.
PREFIXES = {
    **COMMENT_PREFIXES, ".toml": "#", ".yml": "#", ".yaml": "#", ".npmrc": "#", ".ts": "//", ".mjs": "//",
    ".jsonc": "//",
}
YAML_SUFFIXES = {".yml", ".yaml"}

# An `.npmrc` comment is a line that starts with `#`, as in TOML. `.npmrc`
# has no multi-line strings, so the TOML reader finds its comments.
TOML_COMMENT_SUFFIXES = {".toml", ".npmrc"}

# Rust nests block comments, and Slang ends a block comment at the first `*/`, as C does.
NESTED_BLOCK_COMMENTS = {".rs"}

SCRIPT_SUFFIXES = {".ts", ".js", ".mjs", ".jsonc"}

SCRIPT_QUOTES = "'\"`"

ONE_LINE_QUOTES = ("'", '"')

TOML_MULTILINE_QUOTES = ('"""', "'''")

# A YAML block scalar starts with `|` or `>` at the end of a line, with optional chomping and indentation indicators.
BLOCK_SCALAR = re.compile(r"(?:^|\s)[|>][-+0-9]*$")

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
    prefix = PREFIXES[suffix]
    banner = _banner_length(lines, prefix)
    comments: dict[int, _Comment] = {}

    if suffix == ".py":
        found = _python_comments(source, lines)
    elif suffix in TOML_COMMENT_SUFFIXES:
        found = _toml_comments(lines)
    elif suffix in YAML_SUFFIXES:
        found = _yaml_comments(lines)
    else:
        found = _slash_comments(lines, suffix)

    marker = SCRIPT_MARKER if suffix in SCRIPT_SUFFIXES else MARKERS[prefix]

    for row, indent, comment in found:
        prose = _prose(indent, comment, marker)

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
    scanner = _Scanner(nested=suffix in NESTED_BLOCK_COMMENTS, script=suffix in SCRIPT_SUFFIXES)

    for row, line in enumerate(lines, start=FIRST_LINE):
        text = line.lstrip()

        if scanner.in_code and text.startswith("//"):
            yield row, line[:len(line) - len(text)], text.rstrip()
        else:
            scanner.read(line)


def _toml_comments(lines: list[str]) -> Iterator[tuple[int, str, str]]:
    closing: str | None = None

    for row, line in enumerate(lines, start=FIRST_LINE):
        text = line.lstrip()

        if closing is None and text.startswith("#"):
            yield row, line[:len(line) - len(text)], text.rstrip()
        else:
            closing = _open_toml_string(line, closing)


# A line that starts with `#` inside a multi-line string is part of the string. So this returns the closing quotes of
# a multi-line string that is still open at the end of `line`, or `None`. `closing` is the string open before `line`.
def _open_toml_string(line: str, closing: str | None) -> str | None:
    index = 0

    while index < len(line):
        if closing is not None:
            # A basic string escapes with a backslash, and a literal string has no escapes.
            if closing == '"""' and line[index] == "\\":
                index += 2
            elif line.startswith(closing, index):
                index += len(closing)
                closing = None
            else:
                index += 1
            continue

        if line[index] == "#":
            return None

        quotes = next((quotes for quotes in TOML_MULTILINE_QUOTES if line.startswith(quotes, index)), None)

        if quotes is not None:
            closing = quotes
            index += len(quotes)
        elif line[index] in "\"'":
            index = _one_line_string_end(line, index)
        else:
            index += 1

    return closing


def _one_line_string_end(line: str, start: int) -> int:
    quote = line[start]
    index = start + 1

    while index < len(line) and line[index] != quote:
        index += 2 if quote == '"' and line[index] == "\\" else 1

    return index + 1


# The lines of a block scalar are text, so a line in one that starts with `#` is not a YAML comment. A
# block scalar continues while its lines are blank or indented further than the line that started it.
def _yaml_comments(lines: list[str]) -> Iterator[tuple[int, str, str]]:
    scalar_indent: int | None = None

    for row, line in enumerate(lines, start=FIRST_LINE):
        text = line.lstrip()
        indent = len(line) - len(text)

        if scalar_indent is not None:
            if not text or indent > scalar_indent:
                continue

            scalar_indent = None

        if text.startswith("#"):
            yield row, line[:indent], text.rstrip()
        elif BLOCK_SCALAR.search(text.split(" #")[0].rstrip()) is not None:
            scalar_indent = indent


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
#
# In TypeScript and JavaScript, a regular expression is read as code, so a quote inside one opens a string. A quoted
# string cannot continue past its line without a backslash, so the string is closed at the end of the line. A
# template literal ends at the next backtick that is not escaped, so a template nested inside `${}` is not supported.
class _Scanner:
    def __init__(self, nested: bool, script: bool) -> None:
        self.nested = nested
        self.script = script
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

        if self.script and self.closing in ONE_LINE_QUOTES and not line.endswith("\\\n"):
            self.closing = None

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

        if self.script:
            if line[index] in SCRIPT_QUOTES:
                self.closing = line[index]
                self.escapes = True

            return index + 1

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
