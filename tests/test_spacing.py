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


from lib.formatting.spacing import format_spacing


def formatted(source: str) -> str:
    return format_spacing(source).source


def test_two_blank_lines_after_imports_and_around_definitions() -> None:
    source = "import os\nX = 1\ndef a() -> None:\n    pass\nclass B:\n    pass\nY = 2\n"
    expected = "import os\n\n\nX = 1\n\n\ndef a() -> None:\n    pass\n\n\nclass B:\n    pass\n\n\nY = 2\n"

    assert formatted(source) == expected


def test_guarded_imports_count_as_imports() -> None:
    source = "import os\n\nif TYPE_CHECKING:\n    import sys\nX = 1\n"

    assert formatted(source) == "import os\n\nif TYPE_CHECKING:\n    import sys\n\n\nX = 1\n"


def test_constants_keep_zero_or_one_blank_line() -> None:
    source = "A = 1\nB = 2\n\nC = 3\n\n\n\nD = 4\n"

    assert formatted(source) == "A = 1\nB = 2\n\nC = 3\n\nD = 4\n"


def test_class_members_are_separated_by_one_blank_line() -> None:
    source = "class A:\n\n    x = 1\n    def a(self):\n        pass\n\n\n    def b(self):\n        pass\n"
    expected = "class A:\n    x = 1\n\n    def a(self):\n        pass\n\n    def b(self):\n        pass\n"

    assert formatted(source) == expected


def test_one_line_stub_definitions_stay_grouped() -> None:
    source = "class A(Protocol):\n    def a(self) -> int: ...\n    def b(self) -> int: ...\n"

    assert formatted(source) == source


def test_decorators_and_comments_stay_on_their_definition() -> None:
    source = "X = 1\n# Why b exists.\n@property\n\n@cache\n\ndef b() -> int:\n    return 1\n"
    expected = "X = 1\n\n\n# Why b exists.\n@property\n@cache\ndef b() -> int:\n    return 1\n"

    assert formatted(source) == expected


def test_blank_line_before_every_return_that_is_not_first() -> None:
    source = (
        "def f(pairs: list[int]) -> list[int] | None:\n"
        "    if not pairs:\n"
        "        report()\n"
        "        return None\n"
        "    if pairs[0]:\n"
        "\n"
        "        return pairs\n"
        "    # Fall back.\n"
        "    return []\n"
    )
    expected = (
        "def f(pairs: list[int]) -> list[int] | None:\n"
        "    if not pairs:\n"
        "        report()\n"
        "\n"
        "        return None\n"
        "    if pairs[0]:\n"
        "        return pairs\n"
        "\n"
        "    # Fall back.\n"
        "    return []\n"
    )

    assert formatted(source) == expected


def test_continue_and_break_stay_tight() -> None:
    source = "for item in items:\n    check(item)\n\n    continue\n"

    assert formatted(source) == "for item in items:\n    check(item)\n    continue\n"


def test_blank_lines_inside_strings_and_brackets_are_kept() -> None:
    source = 'TEXT = """\n\n\n\nend"""\nVALUES = [\n    1,\n\n\n    2,\n]\n'

    assert formatted(source) == source


def test_long_blank_runs_collapse_inside_bodies() -> None:
    source = "def f() -> None:\n    a()\n\n\n\n    b()\n"

    assert formatted(source) == "def f() -> None:\n    a()\n\n    b()\n"


def test_trailing_blank_lines_are_removed() -> None:
    assert formatted("X = 1\n\n\n") == "X = 1\n"


def test_floating_comment_before_a_first_statement_is_stable() -> None:
    source = "class A:\n\n    # --- Group ---\n\n    def a(self) -> None:\n        pass\n"
    once = formatted(source)

    assert once == "class A:\n    # --- Group ---\n\n    def a(self) -> None:\n        pass\n"
    assert formatted(once) == once
