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


import re
import subprocess

from pathlib import Path

from .shared import FIRST_LINE, Problem, StepResult, unchanged


# Q004 removes escapes that are no longer needed after a string's quotes are converted, as in 'can\'t'.
QUOTE_RULES = "Q000,Q001,Q002,Q003,Q004"
DIAGNOSTIC = re.compile(r"^.+?:(?P<line>\d+):\d+: (?P<rule>Q\d{3}) (?P<message>.+)$")

# `ruff` exits with 1 if it finds problems. The fixed source is still produced in that case.
RUFF_FINISHED = (0, 1)


def format_quotes(source: str, path: str, ruff: Path, config: Path) -> StepResult:
    if not source.strip():
        return unchanged(source)

    command = [
        str(ruff), "check", "--no-cache", "--config", str(config), "--select", QUOTE_RULES, "--fix",
        "--output-format", "concise", "--stdin-filename", path, "-",
    ]
    result = subprocess.run(command, input=source, capture_output=True, text=True, encoding="utf-8")
    problems = tuple(
        Problem(int(match.group("line")), f"{match.group('rule')} {match.group('message')}")
        for match in map(DIAGNOSTIC.match, result.stderr.splitlines())
        if match is not None
    )

    if result.returncode not in RUFF_FINISHED or not result.stdout:
        return unchanged(source, Problem(FIRST_LINE, f"ruff failed: {result.stderr.strip()}"))

    return StepResult(result.stdout, problems)
