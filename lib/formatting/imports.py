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

from collections import Counter
from dataclasses import dataclass

from .shared import INDENT, FIRST_LINE, LINE_LIMIT, Problem, StepResult, unchanged


FUTURE, PLAIN, ABSOLUTE, RELATIVE = range(4)

ImportRecord = tuple[str, int, str | None, str, str | None]


@dataclass(frozen=True)
class _Import:
    group: int
    head: str
    names: tuple[str, ...]
    comment: str | None

    @property
    def one_line(self) -> str:
        if not self.names:
            return self.head

        return f"{self.head} {', '.join(self.names)}"

    def render(self) -> list[str]:
        comment = f"  {self.comment}" if self.comment else ""

        if not self.names or len(self.one_line) <= LINE_LIMIT:
            return [self.one_line + comment]

        return [f"{self.head} ({comment}", *_fill(self.names), ")"]


def format_imports(source: str) -> StepResult:
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return unchanged(source, Problem(error.lineno or FIRST_LINE, f"Can't parse: {error.msg}"))

    run = _leading_imports(tree)

    if not run:
        return unchanged(source)

    first_line = run[0].lineno
    last_line = run[-1].end_lineno or run[-1].lineno
    following = tree.body[tree.body.index(run[-1]) + 1:]
    problem = _unsupported(source, run, first_line, last_line)

    if problem is None and following and following[0].lineno <= last_line:
        problem = Problem(last_line, "Code shares a line with the last import, so the import block was left alone")

    if problem is not None:
        return unchanged(source, problem)

    comments = _trailing_comments(source, first_line, last_line)
    imports = [item for node in run for item in _imports(node, comments.get(node.lineno))]
    ordered = sorted(imports, key=lambda item: (item.group, len(item.one_line)))
    block: list[str] = []

    for index, item in enumerate(ordered):
        if index > 0 and item.group != ordered[index - 1].group:
            block.append("")

        block.extend(item.render())

    lines = source.splitlines(keepends=True)
    replaced = "".join(lines[:first_line - 1]) + "\n".join(block) + "\n" + "".join(lines[last_line:])

    if _records(ast.parse(replaced)) != _records(tree):
        problem = Problem(first_line, "Rewriting the imports would change them, so they were left alone")

        return unchanged(source, problem)

    return StepResult(replaced)


def _leading_imports(tree: ast.Module) -> list[ast.Import | ast.ImportFrom]:
    body = tree.body
    start = 1 if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) else 0
    run: list[ast.Import | ast.ImportFrom] = []

    for node in body[start:]:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            break

        run.append(node)

    return run


def _unsupported(source: str, run: list[ast.Import | ast.ImportFrom], first: int, last: int) -> Problem | None:
    lines_used: Counter[int] = Counter(node.lineno for node in run)
    shared_line = next((line for line, count in lines_used.items() if count > 1), None)

    if shared_line is not None:
        return Problem(shared_line, "Several imports share one line, so the import block was left alone")

    for node in run:
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
            return Problem(node.lineno, "`import *` isn't allowed; import the names explicitly")

    single_lines = {node.lineno for node in run if node.end_lineno == node.lineno}

    for line, own_line in _comments(source, first, last):
        if own_line:
            return Problem(line, "A comment on its own line in the import block; move it onto the import it describes")

        if line not in single_lines:
            return Problem(line, "A comment inside a wrapped import; move it onto a one-line import")

    return None


def _comments(source: str, first: int, last: int) -> list[tuple[int, bool]]:
    lines = source.splitlines()
    found: list[tuple[int, bool]] = []

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        row, column = token.start

        if token.type == tokenize.COMMENT and first <= row <= last:
            found.append((row, lines[row - 1][:column].strip() == ""))

    return found


def _trailing_comments(source: str, first: int, last: int) -> dict[int, str]:
    comments: dict[int, str] = {}

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and first <= token.start[0] <= last:
            comments[token.start[0]] = token.string

    return comments


def _imports(node: ast.Import | ast.ImportFrom, comment: str | None) -> list[_Import]:
    if isinstance(node, ast.Import):
        return [_Import(PLAIN, f"import {_alias(alias)}", (), comment) for alias in node.names]

    module = "." * node.level + (node.module or "")
    group = FUTURE if node.module == "__future__" else RELATIVE if node.level else ABSOLUTE

    return [_Import(group, f"from {module} import", tuple(_alias(alias) for alias in node.names), comment)]


def _alias(alias: ast.alias) -> str:
    return f"{alias.name} as {alias.asname}" if alias.asname else alias.name


def _fill(names: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    current = ""

    for name in names:
        piece = f"{name},"
        candidate = f"{current} {piece}" if current else piece

        if current and len(INDENT + candidate) > LINE_LIMIT:
            lines.append(INDENT + current)
            current = piece
        else:
            current = candidate

    lines.append(INDENT + current)

    return lines


def _records(tree: ast.Module) -> Counter[ImportRecord]:
    records: Counter[ImportRecord] = Counter()

    for node in _leading_imports(tree):
        for alias in node.names:
            if isinstance(node, ast.Import):
                records[("import", 0, None, alias.name, alias.asname)] += 1
            else:
                records[("from", node.level, node.module, alias.name, alias.asname)] += 1

    return records
