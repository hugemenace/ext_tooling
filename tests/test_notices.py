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
import subprocess

from lib import notices
from pathlib import Path
from sync import write_text
from lib.native import PLATFORMS
from lib.project import load_project
from lib.notices import ABOUT_TEMPLATE, NoticesError, about_config, generate_command, third_party_notices


def installed(tool: object) -> str:
    return "cargo-about"


def native_project(root: Path) -> Path:
    write_text(root / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\ncrates = ["native"]\n')
    write_text(root / "native" / "Cargo.toml", '[package]\nname = "demo"\n')

    return root


def test_the_config_lists_only_the_zips_targets() -> None:
    config = about_config([PLATFORMS["linux-x64"], PLATFORMS["windows-x64"]])

    assert config.endswith('\ntargets = ["x86_64-unknown-linux-gnu", "x86_64-pc-windows-msvc"]\n')
    assert '"MIT",' in config


def test_the_command_fails_for_a_license_that_is_not_accepted(tmp_path: Path) -> None:
    command = generate_command("cargo-about", tmp_path / "native", tmp_path / "about.toml", tmp_path / "out.txt")

    assert command[:2] == ["cargo-about", "generate"]
    assert "--fail" in command
    assert "--locked" in command
    assert command[-1] == str(ABOUT_TEMPLATE)


def test_a_project_without_a_native_module_has_no_notices(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\n')

    assert third_party_notices(load_project(tmp_path), [PLATFORMS["linux-x64"]]) is None


def test_a_failing_cargo_about_stops_the_notices(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failed(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "error: failed to satisfy license requirements")

    monkeypatch.setattr(notices, "tool_command", installed)
    monkeypatch.setattr(subprocess, "run", failed)

    with pytest.raises(NoticesError, match="failed to satisfy license requirements"):
        third_party_notices(load_project(native_project(tmp_path)), [PLATFORMS["linux-x64"]])


def test_each_crates_notices_are_joined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def written(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        Path(command[command.index("--output-file") + 1]).write_text("MIT License\\n", encoding="utf-8")

        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(notices, "tool_command", installed)
    monkeypatch.setattr(subprocess, "run", written)

    assert third_party_notices(load_project(native_project(tmp_path)), [PLATFORMS["linux-x64"]]) == b"MIT License\\n"
