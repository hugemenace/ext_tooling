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
import subprocess

from pathlib import Path

from .shared import Problem, StepResult, unchanged


QUOTE_RULES = "Q000,Q001,Q002,Q003"
DIAGNOSTIC = re.compile(r"^.+?:(\d+):\d+: (Q\d{3}) (.+)$")


def format_quotes(source: str, path: str, ruff: Path, config: Path) -> StepResult:
    if not source.strip():
        return unchanged(source)

    command = [
        str(ruff), "check", "--no-cache", "--config", str(config), "--select", QUOTE_RULES, "--fix",
        "--output-format", "concise", "--stdin-filename", path, "-",
    ]
    result = subprocess.run(command, input=source, capture_output=True, text=True, encoding="utf-8")
    problems = tuple(
        Problem(int(match.group(1)), f"{match.group(2)} {match.group(3)}")
        for match in map(DIAGNOSTIC.match, result.stderr.splitlines())
        if match is not None
    )

    if result.returncode not in (0, 1) or not result.stdout:
        return unchanged(source, Problem(1, f"ruff failed: {result.stderr.strip()}"))

    return StepResult(result.stdout, problems)
