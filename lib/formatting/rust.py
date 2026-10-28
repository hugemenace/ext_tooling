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
import tomllib
import subprocess

from pathlib import Path

from .shared import FIRST_LINE, Problem, StepResult, unchanged


CARGO_MANIFEST = "Cargo.toml"

# Cargo uses the 2015 edition for a crate that does not set `edition`.
DEFAULT_EDITION = "2015"

ERROR = re.compile(r"^error: (?P<message>.+)$", re.MULTILINE)
ERROR_LINE = re.compile(r"--> <stdin>:(?P<line>\d+):")


# If the source comes from stdin, rustfmt reads `rustfmt.toml` from its working folder and does not read
# the edition from `Cargo.toml`. So rustfmt runs in the crate's folder and is given the crate's edition.
def format_rust(source: str, path: Path, rustfmt: Path) -> StepResult:
    if not source.strip():
        return unchanged(source)

    crate = crate_folder(path)
    command = [str(rustfmt), "--edition", crate_edition(crate)]
    result = subprocess.run(command, cwd=crate, input=source, capture_output=True, text=True, encoding="utf-8")

    if result.returncode != 0:
        error = ERROR.search(result.stderr)
        line = ERROR_LINE.search(result.stderr)
        message = error.group("message") if error else result.stderr.strip()
        number = int(line.group("line")) if line else FIRST_LINE

        return unchanged(source, Problem(number, f"rustfmt failed: {message}"))

    return StepResult(result.stdout)


def crate_folder(path: Path) -> Path:
    for folder in path.parents:
        if (folder / CARGO_MANIFEST).is_file():
            return folder

    return path.parent


def crate_edition(crate: Path) -> str:
    manifest = crate / CARGO_MANIFEST

    if not manifest.is_file():
        return DEFAULT_EDITION

    with manifest.open("rb") as file:
        edition: object = tomllib.load(file).get("package", {}).get("edition", DEFAULT_EDITION)

    return str(edition)
