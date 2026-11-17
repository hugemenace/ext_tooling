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


import pytest

from pathlib import Path
from lib.project import ProjectError, load_project


def write_config(root: Path, text: str) -> Path:
    (root / "ext.toml").write_text(text, encoding="utf-8")

    return root


def test_every_known_key_loads(tmp_path: Path) -> None:
    write_config(
        tmp_path, 'name = "Demo"\ntagline = "A demo"\nyear = 2026\ncrates = ["native"]\nplatforms = ["linux-x64"]\n',
    )
    project = load_project(tmp_path)

    assert project.crates == ("native",)
    assert project.platforms == ("linux-x64",)


def test_a_misspelt_key_is_an_error(tmp_path: Path) -> None:
    write_config(
        tmp_path, 'name = "Demo"\ntagline = "A demo"\nyear = 2026\nplatfroms = ["linux-x64"]\ncrate = ["native"]\n',
    )

    with pytest.raises(ProjectError, match="unknown keys: crate, platfroms"):
        load_project(tmp_path)
