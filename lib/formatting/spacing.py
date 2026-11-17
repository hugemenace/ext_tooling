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

from enum import Enum
from dataclasses import dataclass
from collections.abc import Iterator

from .shared import FIRST_LINE, NESTED_BLANK_LINES, TOP_LEVEL_BLANK_LINES, Problem, StepResult, unchanged


DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
IMPORTS = (ast.Import, ast.ImportFrom)


class Scope(Enum):
    MODULE = "module"
    CLASS = "class"
    BLOCK = "block"


@dataclass(frozen=True)
class _Rule:
    count: int
    exact: bool

    @property
    def is_tight(self) -> bool:
        return self.exact and self.count == 0

    def apply(self, found: int) -> int:
        return self.count if self.exact else min(found, self.count)


@dataclass(frozen=True)
class _Layout:
    lines: list[str]
    protected: set[int]
    comments: dict[int, int]


def format_spacing(source: str) -> StepResult:
    try:
        tree = ast.parse(source)
        layout = _layout(source)
    except (SyntaxError, tokenize.TokenError) as error:
        line = error.lineno if isinstance(error, SyntaxError) else FIRST_LINE

        return unchanged(source, Problem(line or FIRST_LINE, f"Can't parse: {error}"))

    rules: dict[int, _Rule] = {}

    for statements, scope in _blocks(tree):
        for index, statement in enumerate(statements):
            if index == 0 and scope is Scope.MODULE:
                continue

            rule = _exactly(0) if index == 0 else _rule(statements[index - 1], statement, scope)
            line = _first_line(statement, layout, rule.is_tight)

            if _starts_line(statement, line, layout):
                rules[line] = rule

    for statement in ast.walk(tree):
        if isinstance(statement, DEFINITIONS) and statement.decorator_list:
            for decorator in statement.decorator_list[1:]:
                rules[decorator.lineno] = _exactly(0)

            rules[statement.lineno] = _exactly(0)

    return StepResult(_rebuild(layout, rules))


def _layout(source: str) -> _Layout:
    lines = source.splitlines(keepends=True)
    protected: set[int] = set()
    comments: dict[int, int] = {}
    depth = 0

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        (start_row, start_column), (end_row, _) = token.start, token.end

        if token.type == tokenize.OP and token.string in "([{":
            depth += 1
        elif token.type == tokenize.OP and token.string in ")]}":
            depth -= 1
        elif token.type == tokenize.NL and depth > 0:
            protected.add(start_row)
        elif token.type == tokenize.COMMENT and lines[start_row - 1][:start_column].strip() == "":
            comments[start_row] = start_column

        protected.update(range(start_row + 1, end_row + 1))

    return _Layout(lines, protected, comments)


def _blocks(tree: ast.Module) -> Iterator[tuple[list[ast.stmt], Scope]]:
    yield tree.body, Scope.MODULE

    for node in ast.walk(tree):
        if isinstance(node, ast.Module):
            continue

        for field in ("body", "orelse", "finalbody"):
            statements = getattr(node, field, None)

            if isinstance(statements, list) and statements and isinstance(statements[0], ast.stmt):
                is_class_body = isinstance(node, ast.ClassDef) and field == "body"

                yield statements, Scope.CLASS if is_class_body else Scope.BLOCK


def _first_line(statement: ast.stmt, layout: _Layout, through_blank_lines: bool) -> int:
    # If a rule removes the blank lines above a statement, any comment above those blank lines becomes attached to the
    # statement. The comment is treated as attached from the start, so a second run gives the same result as the first.
    line = statement.lineno

    if isinstance(statement, DEFINITIONS) and statement.decorator_list:
        line = min(decorator.lineno for decorator in statement.decorator_list)

    while True:
        above = line - 1

        while through_blank_lines and above > 0 and _is_blank(layout, above):
            above -= 1

        if layout.comments.get(above) != statement.col_offset:
            return line

        line = above


def _is_blank(layout: _Layout, number: int) -> bool:
    return layout.lines[number - 1].strip() == "" and number not in layout.protected


def _starts_line(statement: ast.stmt, line: int, layout: _Layout) -> bool:
    if line != statement.lineno:
        return True

    return layout.lines[line - 1][:statement.col_offset].strip() == ""


def _rule(previous: ast.stmt, statement: ast.stmt, scope: Scope) -> _Rule:
    either_is_definition = isinstance(previous, DEFINITIONS) or isinstance(statement, DEFINITIONS)

    if scope is not Scope.BLOCK and _is_one_line_definition(previous) and _is_one_line_definition(statement):
        return _at_most(NESTED_BLANK_LINES)

    if scope is Scope.MODULE:
        if either_is_definition or (_is_import_like(previous) and not _is_import_like(statement)):
            return _exactly(TOP_LEVEL_BLANK_LINES)

        return _at_most(NESTED_BLANK_LINES)

    if scope is Scope.CLASS:
        return _exactly(NESTED_BLANK_LINES) if either_is_definition else _at_most(NESTED_BLANK_LINES)

    if isinstance(statement, ast.Return):
        return _exactly(NESTED_BLANK_LINES)

    if isinstance(statement, (ast.Continue, ast.Break)):
        return _exactly(0)

    return _at_most(NESTED_BLANK_LINES)


def _is_import_like(statement: ast.stmt) -> bool:
    if isinstance(statement, IMPORTS):
        return True

    if isinstance(statement, (ast.If, ast.Try)):
        return all(isinstance(child, IMPORTS) for child in statement.body)

    return False


def _is_one_line_definition(statement: ast.stmt) -> bool:
    if not isinstance(statement, DEFINITIONS) or statement.decorator_list:
        return False

    return statement.end_lineno == statement.lineno


def _exactly(count: int) -> _Rule:
    return _Rule(count, exact=True)


def _at_most(count: int) -> _Rule:
    return _Rule(count, exact=False)


def _rebuild(layout: _Layout, rules: dict[int, _Rule]) -> str:
    output: list[str] = []
    blanks = 0

    for number, line in enumerate(layout.lines, start=FIRST_LINE):
        if _is_blank(layout, number):
            blanks += 1
            continue

        if blanks or number in rules:
            indented = line.startswith((" ", "\t"))
            default = _at_most(NESTED_BLANK_LINES if indented else TOP_LEVEL_BLANK_LINES)
            output.extend(["\n"] * rules.get(number, default).apply(blanks))
            blanks = 0

        output.append(line)

    if output and not output[-1].endswith("\n"):
        output[-1] += "\n"

    return "".join(output)
