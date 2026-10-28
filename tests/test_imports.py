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


from lib.formatting.imports import format_imports


def formatted(source: str) -> str:
    return format_imports(source).source


def messages(source: str) -> list[str]:
    return [problem.message for problem in format_imports(source).problems]


def test_groups_are_ordered_and_sorted_by_length() -> None:
    source = (
        "from . import ui\n"
        "import importlib\n"
        "from typing import Any, cast\n"
        "import os\n"
        "from types import ModuleType\n"
        "from . import config\n"
        "\n\nX = 1\n"
    )
    expected = (
        "import os\n"
        "import importlib\n"
        "\n"
        "from typing import Any, cast\n"
        "from types import ModuleType\n"
        "\n"
        "from . import ui\n"
        "from . import config\n"
        "\n\nX = 1\n"
    )

    assert formatted(source) == expected


def test_ties_keep_their_original_order() -> None:
    source = "import bbb\nimport aaa\n"

    assert formatted(source) == source


def test_future_imports_stay_first() -> None:
    source = "import os\nfrom __future__ import annotations\n"

    assert formatted(source) == "from __future__ import annotations\n\nimport os\n"


def test_combined_plain_imports_are_split() -> None:
    assert formatted("import sys, os as system\n") == "import sys\nimport os as system\n"


def test_long_imports_wrap_and_fill_each_line() -> None:
    names = ", ".join(f"name_{index:02}" for index in range(20))
    result = formatted(f"from package.module import {names}\n").splitlines()

    assert result[0] == "from package.module import ("
    assert result[-1] == ")"
    assert all(line.startswith("    ") and line.endswith(",") for line in result[1:-1])
    assert all(len(line) <= 120 for line in result)
    assert len(result) == 4


def test_short_wrapped_imports_are_joined() -> None:
    source = "from bpy.types import (\n    Context,\n    Operator,\n)\n"

    assert formatted(source) == "from bpy.types import Context, Operator\n"


def test_wrapped_imports_sort_by_their_one_line_length() -> None:
    long_names = ", ".join(f"name_{index:02}" for index in range(20))
    source = f"from .a import {long_names}\nfrom .b import c\n"

    assert formatted(source).startswith("from .b import c\nfrom .a import (\n")


def test_trailing_comments_stay_and_are_not_counted() -> None:
    source = "import abcdef\nimport abc  # pyright: ignore[reportMissingImports]\n"

    assert formatted(source) == "import abc  # pyright: ignore[reportMissingImports]\nimport abcdef\n"


def test_own_line_comment_leaves_the_file_alone() -> None:
    source = "import os\n# needed for paths\nimport sys\n"

    assert formatted(source) == source
    assert "comment on its own line" in messages(source)[0]


def test_star_imports_are_reported() -> None:
    source = "from os.path import *\n"

    assert formatted(source) == source
    assert "`import *`" in messages(source)[0]


def test_guarded_imports_are_left_alone() -> None:
    source = "import sys\nimport os\n\nif TYPE_CHECKING:\n    import zzz\n    import a\n"

    assert formatted(source) == "import os\nimport sys\n\nif TYPE_CHECKING:\n    import zzz\n    import a\n"


def test_code_on_the_last_import_line_leaves_the_file_alone() -> None:
    source = "import sys\nimport os; X = 1\n"

    assert formatted(source) == source
    assert messages(source)


def test_formatting_twice_changes_nothing() -> None:
    names = ", ".join(f"name_{index:02}" for index in range(20))
    once = formatted(f"from . import x\nimport os, sys\nfrom a.b import {names}\nfrom c import d\n\n\ny = 1\n")

    assert formatted(once) == once
