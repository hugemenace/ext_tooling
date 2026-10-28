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
from lib.formatting.rust import DEFAULT_EDITION, format_rust, crate_folder, crate_edition


RUSTFMT = Path(shutil.which("rustfmt") or "rustfmt")

needs_rustfmt = pytest.mark.skipif(shutil.which("rustfmt") is None, reason="rustfmt isn't installed")


def crate(root: Path, edition: str | None = "2024", rustfmt: str | None = None) -> Path:
    (root / "src").mkdir(parents=True)
    package = '[package]\nname = "demo"\nversion = "1.0.0"\n'
    (root / "Cargo.toml").write_text(package + (f'edition = "{edition}"\n' if edition else ""))

    if rustfmt is not None:
        (root / "rustfmt.toml").write_text(rustfmt)

    return root / "src" / "lib.rs"


def test_the_crate_is_the_nearest_folder_with_a_manifest(tmp_path: Path) -> None:
    path = crate(tmp_path / "native")

    assert crate_folder(path / "nested" / "deep.rs") == tmp_path / "native"
    assert crate_folder(tmp_path / "loose.rs") == tmp_path


def test_the_edition_comes_from_the_manifest(tmp_path: Path) -> None:
    crate(tmp_path / "set")
    crate(tmp_path / "unset", edition=None)

    assert crate_edition(tmp_path / "set") == "2024"
    assert crate_edition(tmp_path / "unset") == DEFAULT_EDITION
    assert crate_edition(tmp_path) == DEFAULT_EDITION


@needs_rustfmt
def test_rust_is_formatted_with_the_crates_settings(tmp_path: Path) -> None:
    path = crate(tmp_path, rustfmt="max_width = 40\n")
    source = "fn f() -> u32 { let total = first_value + second_value; total }\n"

    assert format_rust(source, path, RUSTFMT).source == (
        "fn f() -> u32 {\n    let total =\n        first_value + second_value;\n    total\n}\n"
    )


@needs_rustfmt
def test_the_crates_edition_is_used(tmp_path: Path) -> None:
    source = "fn f() { let gen = 1; }\n"

    assert not format_rust(source, crate(tmp_path / "old", edition="2021"), RUSTFMT).problems
    assert format_rust(source, crate(tmp_path / "new", edition="2024"), RUSTFMT).problems


@needs_rustfmt
def test_a_parse_error_is_reported_on_its_line(tmp_path: Path) -> None:
    source = "fn f() {\n    let x = ;\n}\n"
    result = format_rust(source, crate(tmp_path), RUSTFMT)

    assert result.source == source
    assert [(problem.line, problem.message) for problem in result.problems] == [
        (2, "rustfmt failed: expected expression, found `;`"),
    ]
