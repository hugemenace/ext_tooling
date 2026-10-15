# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


from dataclasses import dataclass


LINE_LIMIT = 120
INDENT = "    "

# Lines are numbered from 1, as in editors and Python's own tracebacks.
FIRST_LINE = 1

# Around top-level definitions, after the import block and after the banner. Also the most in a row at module level.
TOP_LEVEL_BLANK_LINES = 2

# Between class members and before a return. Also the most in a row inside any body.
NESTED_BLANK_LINES = 1


@dataclass(frozen=True)
class Problem:
    line: int
    message: str


@dataclass(frozen=True)
class StepResult:
    source: str
    problems: tuple[Problem, ...] = ()


def unchanged(source: str, *problems: Problem) -> StepResult:
    return StepResult(source, problems)
