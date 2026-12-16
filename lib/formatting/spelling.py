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

from pathlib import Path

from .shared import FIRST_LINE, Problem, StepResult


DICTIONARY_PATH = "site-packages/codespell_lib/data/dictionary_en-GB_to_en-US.txt"
DICTIONARY_GLOBS = (f"lib/python*/{DICTIONARY_PATH}", f"Lib/{DICTIONARY_PATH}")
# The British spellings codespell's dictionary is missing. The file has no
# comments, as in codespell's own format, so codespell can read it too.
EXTRA_DICTIONARY = Path(__file__).resolve().parent / "british_spellings.txt"
ENTRY_SEPARATOR = "->"

# A line holding this marker is left alone, for a British spelling that has to stay, such as a
# unit name a user can type. It is codespell's own marker, so codespell also skips the line.
IGNORE_MARKER = "codespell:ignore"

# URLs and API names keep their spelling. The API names are the `{"CANCELLED"}` a Blender operator
# returns, GitHub Actions' `cancelled()` status function, which is also Python's `Future.cancelled()`, a
# GitHub Actions job's `'cancelled'` result, and Python's `CancelledError`. An escape such as `\n` is
# split off too, so the word after it is checked. The group keeps each one in the split, at an odd index.
KEPT = re.compile(
    r"(https?://\S+|\\[nrt]|\bCANCELLED\b|\bcancelled\(\)|'cancelled'|\bCancelledError\b)",  # codespell:ignore
)
TOKEN = re.compile(r"[A-Za-z0-9_]+")

# The words of a name in any case: `BakeSet` is `Bake` and `Set`, and `BAKE_SET` is `BAKE` and `SET`.
WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def find_dictionary(venv: Path) -> Path | None:
    for pattern in DICTIONARY_GLOBS:
        for path in venv.glob(pattern):
            return path

    return None


def load_spellings(dictionary: Path) -> dict[str, str]:
    spellings: dict[str, str] = {}

    for source in (dictionary, EXTRA_DICTIONARY):
        for line in source.read_text(encoding="utf-8").splitlines():
            if line:
                british, us = line.split(ENTRY_SEPARATOR)
                spellings[british] = us.strip()

    return spellings


def format_spelling(source: str, path: Path, spellings: dict[str, str]) -> StepResult:
    lines = source.split("\n")
    problems = [
        Problem(FIRST_LINE, _rename_message(f"The file name `{path.name}`", word, spellings))
        for word in WORD.findall(path.name)
        if word.lower() in spellings
    ]

    for index, line in enumerate(lines):
        if IGNORE_MARKER in line:
            continue

        number = index + FIRST_LINE
        parts = KEPT.split(line)

        for position in range(0, len(parts), 2):
            parts[position] = TOKEN.sub(
                lambda match: _fix_token(match.group(), number, problems, spellings),
                parts[position],
            )

        lines[index] = "".join(parts)

    # A name used twice on one line is reported once.
    return StepResult("\n".join(lines), tuple(dict.fromkeys(problems)))


def _fix_token(token: str, number: int, problems: list[Problem], spellings: dict[str, str]) -> str:
    words = WORD.findall(token)
    british = [word for word in words if word.lower() in spellings]

    if not british:
        return token

    # A plain word is fixed in place. A word inside a name, such as `bake_set`, is reported
    # instead, since the name may be used in other files, other languages or users' saved data.
    if words == [token]:
        fixed = _match_case(token, spellings[token.lower()])

        if fixed is not None:
            return fixed

    problems.extend(Problem(number, _rename_message(f"`{token}`", word, spellings)) for word in british)

    return token


def _match_case(word: str, us: str) -> str | None:
    if word.islower():
        return us

    if word.isupper():
        return us.upper()

    if word[0].isupper() and word[1:].islower():
        return us.capitalize()

    return None


def _rename_message(subject: str, word: str, spellings: dict[str, str]) -> str:
    us = spellings[word.lower()]

    return f'{subject} spells "{word}" the British way; rename it to use "{_match_case(word, us) or us}"'
