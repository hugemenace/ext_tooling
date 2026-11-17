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


import io
import pytest
import tarfile
import install_cargo_tools

from pathlib import Path
from install_cargo_tools import InstallError
from lib.cargo_tools import CARGO_ABOUT, CARGO_AUDIT, CargoTool


def fake_download(tool: CargoTool, executable: bool, calls: list[str]) -> object:
    def download(repository: str, tag: str, file_name: str, project: str, destination: Path) -> None:
        calls.append(f"{repository} {tag} {file_name}")
        buffer = io.BytesIO()

        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            name = f"{tool.folder}/{tool.name}" if executable else f"{tool.folder}/README.md"
            member = tarfile.TarInfo(name)
            member.size = len(b"binary")
            tar.addfile(member, io.BytesIO(b"binary"))

        destination.write_bytes(buffer.getvalue())

    return download


def test_each_tool_comes_from_its_pinned_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(install_cargo_tools, "download_release_file", fake_download(CARGO_AUDIT, True, calls))

    folder = install_cargo_tools.install(CARGO_AUDIT, tmp_path)

    assert (folder / "cargo-audit").read_bytes() == b"binary"
    assert calls == ["rustsec/rustsec cargo-audit/v0.22.2 cargo-audit-x86_64-unknown-linux-musl-v0.22.2.tgz"]


def test_an_installed_tool_is_reused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(install_cargo_tools, "download_release_file", fake_download(CARGO_ABOUT, True, calls))

    first = install_cargo_tools.install(CARGO_ABOUT, tmp_path)

    assert install_cargo_tools.install(CARGO_ABOUT, tmp_path) == first
    assert len(calls) == 1


def test_an_archive_without_the_executable_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install_cargo_tools, "download_release_file", fake_download(CARGO_ABOUT, False, []))

    with pytest.raises(InstallError, match="has no cargo-about executable"):
        install_cargo_tools.install(CARGO_ABOUT, tmp_path)
