# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import re

from dataclasses import dataclass

from .shared import FIRST_LINE, TOP_LEVEL_BLANK_LINES, Problem, StepResult


HOLDERS = "Tristan S. & Ian J. (Huge Menace)"
COPYRIGHT = re.compile(r"Copyright \(C\) (?P<year>\d{4}) ")
COMMENT_PREFIXES = {".py": "#", ".sh": "#", ".rs": "//", ".js": "//"}

# rustfmt allows at most one blank line in a row, so Rust files can't
# have the two that separate the banner from the code everywhere else.
BLANK_LINES_AFTER = {".rs": 1}


@dataclass(frozen=True)
class Banner:
    art: str
    name: str
    tagline: str

    def lines(self, prefix: str, year: int) -> list[str]:
        art = [f"{prefix} {line}".rstrip() for line in self.art.strip("\n").splitlines()]

        identity = [f"{prefix} {self.name}: {self.tagline}", f"{prefix} Copyright (C) {year} {HOLDERS}"]

        return [*art, *identity, f"{prefix} ~~~"]


def format_header(source: str, suffix: str, banner: Banner, current_year: int) -> StepResult:
    prefix = COMMENT_PREFIXES[suffix]
    lines = source.splitlines(keepends=True)
    shebang = lines.pop(0) if lines and lines[0].startswith("#!") else ""
    end = _existing_end(lines, prefix)
    problems: list[Problem] = []
    year = current_year

    if end is not None:
        match = COPYRIGHT.search("".join(lines[:end + 1]))

        if match is None:
            problems.append(Problem(FIRST_LINE, "The banner has no copyright year, so it was given this year"))
        else:
            year = int(match.group("year"))

        lines = lines[end + 1:]

    while lines and lines[0].strip() == "":
        lines.pop(0)

    header = "\n".join(banner.lines(prefix, year)) + "\n"
    separator = "\n" * BLANK_LINES_AFTER.get(suffix, TOP_LEVEL_BLANK_LINES) if lines else ""

    return StepResult(shebang + header + separator + "".join(lines), tuple(problems))


def _existing_end(lines: list[str], prefix: str) -> int | None:
    for index, line in enumerate(lines):
        if not line.startswith(prefix):
            return None

        if line.rstrip() == f"{prefix} ~~~":
            return index

    return None
