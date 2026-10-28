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


from lib.formatting.headers import WORDMARK, Banner, format_header


BANNER = Banner(name="Demo", tagline="A demo extension")


def header(year: int, prefix: str = "#") -> str:
    art = "".join(f"{prefix}  {line}\n" for line in WORDMARK)
    identity = f"{prefix} Demo: A demo extension\n{prefix} Copyright (C) {year} Tristan S. & Ian J. (Huge Menace)\n"

    return f"{prefix}\n{art}{prefix}\n{identity}{prefix} ~~~\n"


def test_missing_banner_is_added_with_this_year() -> None:
    result = format_header("import os\n", ".py", BANNER, 2027)

    assert result.source == header(2027) + "\n\nimport os\n"


def test_existing_banner_is_rebuilt_and_keeps_its_year() -> None:
    source = "# OLD ART\n# Demo Blender Add-on\n# Copyright (C) 2024 Someone\n# ~~~\n\nimport os\n"

    assert format_header(source, ".py", BANNER, 2027).source == header(2024) + "\n\nimport os\n"


def test_empty_file_gets_only_the_banner() -> None:
    assert format_header("", ".py", BANNER, 2027).source == header(2027)


def test_rust_files_use_line_comments_and_one_blank_line() -> None:
    result = format_header("use pyo3::prelude::*;\n", ".rs", BANNER, 2027)

    assert result.source == header(2027, "//") + "\nuse pyo3::prelude::*;\n"


def test_slang_files_use_line_comments_and_two_blank_lines() -> None:
    result = format_header("module gpu;\n", ".slang", BANNER, 2027)

    assert result.source == header(2027, "//") + "\n\nmodule gpu;\n"


def test_shebang_stays_first() -> None:
    result = format_header("#!/bin/sh\necho hi\n", ".sh", BANNER, 2027)

    assert result.source == "#!/bin/sh\n" + header(2027) + "\n\necho hi\n"


def test_comment_without_a_banner_is_kept_below_it() -> None:
    result = format_header("# A note.\nimport os\n", ".py", BANNER, 2027)

    assert result.source == header(2027) + "\n\n# A note.\nimport os\n"


def test_formatting_twice_changes_nothing() -> None:
    once = format_header("import os\n", ".py", BANNER, 2027).source

    assert format_header(once, ".py", BANNER, 2030).source == once
