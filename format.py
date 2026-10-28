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


import os
import sys
import shutil
import difflib
import argparse
import datetime
import subprocess

from pathlib import Path
from dataclasses import dataclass
from lib.formatting.shared import Problem
from lib.formatting.rust import format_rust
from lib.formatting.length import check_length
from lib.formatting.quotes import format_quotes
from concurrent.futures import ThreadPoolExecutor
from lib.formatting.imports import format_imports
from lib.formatting.spacing import format_spacing
from lib.formatting.wrapping import format_wrapping
from lib.formatting.comments import format_comments
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.project import Project, ProjectError, load_project
from lib.formatting.headers import COMMENT_PREFIXES, Banner, format_header


STEPS = ("headers", "rustfmt", "quotes", "imports", "spacing", "wrapping", "comments", "length")

# Slang has no formatter, so a Slang file gets only the banner, the comment wrapping and the length check.
STEP_SUFFIXES = {
    "headers": set(COMMENT_PREFIXES),
    "rustfmt": {".rs"},
    "quotes": {".py"},
    "imports": {".py"},
    "spacing": {".py"},
    "wrapping": {".py"},
    "comments": {".py", ".rs", ".slang", ".toml", ".yml", ".yaml", ".npmrc", ".ts", ".js", ".mjs", ".jsonc"},
    "length": {".py", ".rs", ".slang"},
}

FORMATTED_SUFFIXES = set().union(*STEP_SUFFIXES.values())

TEMPLATE_SUFFIX = ".template"


@dataclass(frozen=True)
class Settings:
    banner: Banner
    ruff: Path | None
    ruff_config: Path
    rustfmt: Path | None
    steps: tuple[str, ...]
    year: int


@dataclass(frozen=True)
class Outcome:
    path: Path
    original: str
    formatted: str
    problems: tuple[tuple[str, Problem], ...]

    @property
    def changed(self) -> bool:
        return self.original != self.formatted


# `sync.py` copies a template into other repositories as the file it names, such as
# `ci.yml`. So a template is formatted as that file, which keeps each copy formatted.
#
# A name that starts with a dot, such as `.npmrc`, has no suffix, so the name itself is used as the file's type.
def format_suffix(path: Path) -> str:
    named = Path(path.stem) if path.suffix == TEMPLATE_SUFFIX else path

    return named.suffix or (named.name if named.name.startswith(".") else "")


def format_source(source: str, path: Path, settings: Settings) -> tuple[str, tuple[tuple[str, Problem], ...]]:
    source = source.replace("\r\n", "\n")
    suffix = format_suffix(path)
    problems: list[tuple[str, Problem]] = []

    for step in settings.steps:
        if suffix not in STEP_SUFFIXES[step]:
            continue

        if step == "headers":
            result = format_header(source, suffix, settings.banner, settings.year)
        elif step == "rustfmt":
            assert settings.rustfmt is not None
            result = format_rust(source, path, settings.rustfmt)
        elif step == "quotes":
            assert settings.ruff is not None
            result = format_quotes(source, path.as_posix(), settings.ruff, settings.ruff_config)
        elif step == "imports":
            result = format_imports(source)
        elif step == "spacing":
            result = format_spacing(source)
        elif step == "wrapping":
            result = format_wrapping(source)
        elif step == "comments":
            result = format_comments(source, suffix)
        else:
            result = check_length(source)

        source = result.source
        problems.extend((step, problem) for problem in result.problems)

    return source, tuple(problems)


def candidate_files(root: Path, paths: list[Path]) -> list[Path]:
    output = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    files = [root / name for name in output.split("\0") if name]
    explicit = [path for path in paths if path.is_file()]
    directories = [path for path in paths if path.is_dir()]

    if paths:
        files = [file for file in files if any(file.is_relative_to(directory) for directory in directories)]
        files.extend(path for path in explicit if path not in files)

    return sorted(file for file in files if format_suffix(file) in FORMATTED_SUFFIXES and file.is_file())


def _format_file(path: Path, settings: Settings) -> Outcome:
    with path.open(encoding="utf-8", newline="") as file:
        original = file.read()

    formatted, problems = format_source(original, path, settings)

    return Outcome(path, original, formatted, problems)


def _settings(project: Project, steps: tuple[str, ...], files: list[Path]) -> Settings:
    ruff: Path | None = project.venv_executable("ruff")
    rustfmt = shutil.which("rustfmt")

    if not ruff.is_file():
        found = shutil.which("ruff")
        ruff = Path(found) if found else None

    if "quotes" in steps and ruff is None:
        raise ProjectError("ruff isn't installed; run the bootstrap script first")

    if "rustfmt" in steps and rustfmt is None and any(file.suffix in STEP_SUFFIXES["rustfmt"] for file in files):
        raise ProjectError("rustfmt isn't installed; install Rust with rustup first")

    return Settings(
        banner=Banner(project.name, project.tagline),
        ruff=ruff,
        ruff_config=project.tooling / "ruff.base.toml",
        rustfmt=Path(rustfmt) if rustfmt else None,
        steps=steps,
        year=datetime.date.today().year,
    )


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Format the repository's source files.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Change nothing; fail if any file would change.")
    mode.add_argument("--diff", action="store_true", help="Change nothing; print what would change.")
    parser.add_argument("--only", help=f"Comma-separated steps to run, from: {', '.join(STEPS)}.")
    parser.add_argument("paths", nargs="*", type=Path, help="Files or folders to format. Defaults to all of them.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()
    steps = tuple(arguments.only.split(",")) if arguments.only else STEPS
    unknown = [step for step in steps if step not in STEPS]

    if unknown:
        print(f"format: unknown steps: {', '.join(unknown)}", file=sys.stderr)

        return USAGE_ERROR

    try:
        project = load_project()
        files = candidate_files(project.root, [path.resolve() for path in arguments.paths])
        settings = _settings(project, steps, files)
    except ProjectError as error:
        print(f"format: {error}", file=sys.stderr)

        return USAGE_ERROR

    with ThreadPoolExecutor(max_workers=os.cpu_count()) as executor:
        outcomes = list(executor.map(_format_file, files, [settings] * len(files)))

    changed = [outcome for outcome in outcomes if outcome.changed]
    problem_count = 0

    for outcome in outcomes:
        relative = outcome.path.relative_to(project.root).as_posix()

        if outcome.changed and arguments.diff:
            diff = difflib.unified_diff(
                outcome.original.splitlines(keepends=True),
                outcome.formatted.splitlines(keepends=True),
                f"a/{relative}",
                f"b/{relative}",
            )
            sys.stdout.writelines(diff)
        elif outcome.changed and arguments.check:
            print(f"Would reformat {relative}")
        elif outcome.changed:
            with outcome.path.open("w", encoding="utf-8", newline="") as file:
                file.write(outcome.formatted)

            print(f"Formatted {relative}")

        for step, problem in outcome.problems:
            print(f"{relative}:{problem.line}: {step}: {problem.message}")
            problem_count += 1

    verb = "formatted" if not (arguments.check or arguments.diff) else "would change"
    print(f"{len(files)} files checked, {len(changed)} {verb}, {problem_count} problems", file=sys.stderr)

    if problem_count or (changed and (arguments.check or arguments.diff)):
        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
