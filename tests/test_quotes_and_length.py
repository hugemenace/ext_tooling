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


import shutil
import pytest

from pathlib import Path
from lib.project import TOOLING_DIRECTORY
from lib.formatting.length import check_length
from lib.formatting.quotes import format_quotes


RUFF = TOOLING_DIRECTORY / ".venv" / "bin" / "ruff"
RUFF_PATH = RUFF if RUFF.is_file() else Path(shutil.which("ruff") or "ruff")
CONFIG = TOOLING_DIRECTORY / "ruff.base.toml"

needs_ruff = pytest.mark.skipif(not RUFF.is_file() and shutil.which("ruff") is None, reason="ruff isn't installed")


@needs_ruff
def test_single_quotes_become_double() -> None:
    source = "x = 'a'\ny = {'key': f'{x}'}\nz = '''text'''\n"

    assert format_quotes(source, "demo.py", RUFF_PATH, CONFIG).source == (
        'x = "a"\ny = {"key": f"{x}"}\nz = """text"""\n'
    )


@needs_ruff
def test_strings_needing_escapes_are_left_alone() -> None:
    source = "x = 'say \"hi\"'\n"

    assert format_quotes(source, "demo.py", RUFF_PATH, CONFIG).source == source


@needs_ruff
def test_escapes_made_unnecessary_by_the_conversion_are_removed() -> None:
    source = "x = 'can\\'t'\n"

    assert format_quotes(source, "demo.py", RUFF_PATH, CONFIG).source == 'x = "can\'t"\n'


def test_long_lines_are_reported_not_changed() -> None:
    source = "x = 1\n" + "y = '" + "a" * 120 + "'\n"
    result = check_length(source)

    assert result.source == source
    assert [problem.line for problem in result.problems] == [2]
