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
import hashlib
import tarfile
import install_blender

from pathlib import Path
from lib.versions import Version
from lib.blender import LATEST, DIGESTS, MINIMUM
from install_blender import InstallError, archive_url, checksums_url, expected_digest


RELEASE_FOLDER = "https://download.blender.org/release/Blender4.5"
CHECKSUMS = "aaa  blender-4.5.0-macos-arm64.dmg\nbbb  blender-4.5.0-linux-x64.tar.xz\n"


def test_downloads_come_from_the_versions_release_folder() -> None:
    assert archive_url(Version(4, 5, 0)) == f"{RELEASE_FOLDER}/blender-4.5.0-linux-x64.tar.xz"
    assert checksums_url(Version(4, 5, 0)) == f"{RELEASE_FOLDER}/blender-4.5.0.sha256"


def test_the_linux_archives_checksum_is_picked_out() -> None:
    assert expected_digest(CHECKSUMS, "blender-4.5.0-linux-x64.tar.xz") == "bbb"

    with pytest.raises(InstallError, match="isn't in Blender's published checksums"):
        expected_digest(CHECKSUMS, "blender-4.5.0-windows-x64.zip")


VERSION = Version(4, 5, 0)
ARCHIVE = "blender-4.5.0-linux-x64.tar.xz"


def make_archive() -> bytes:
    buffer = io.BytesIO()

    with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
        member = tarfile.TarInfo("blender-4.5.0-linux-x64/blender")
        member.size = len(b"binary")
        tar.addfile(member, io.BytesIO(b"binary"))

    return buffer.getvalue()


def serve(monkeypatch: pytest.MonkeyPatch, content: bytes) -> list[str]:
    requested: list[str] = []

    def fake_open(url: str) -> io.BytesIO:
        requested.append(url)

        return io.BytesIO(content)

    monkeypatch.setattr(install_blender, "open_url", fake_open)

    return requested


def test_every_installed_version_has_a_pinned_digest() -> None:
    assert set(DIGESTS) == {MINIMUM, LATEST}
    assert all(len(digest) == len(hashlib.sha256().hexdigest()) for digest in DIGESTS.values())


def test_a_download_is_checked_and_kept_in_the_archives_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    requested = serve(monkeypatch, content)

    binary = install_blender.install(VERSION, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert binary.read_bytes() == b"binary"
    assert requested == [archive_url(VERSION)]
    assert (tmp_path / "keep" / ARCHIVE).read_bytes() == content


def test_a_kept_archive_is_used_without_a_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / ARCHIVE).write_bytes(content)
    requested = serve(monkeypatch, b"")

    binary = install_blender.install(VERSION, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert binary.read_bytes() == b"binary"
    assert requested == []


def test_a_kept_archive_that_does_not_match_is_downloaded_again(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    content = make_archive()
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / ARCHIVE).write_bytes(b"tampered")
    requested = serve(monkeypatch, content)

    install_blender.install(VERSION, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert requested == [archive_url(VERSION)]
    assert (tmp_path / "keep" / ARCHIVE).read_bytes() == content


def test_a_download_that_does_not_match_is_refused_and_not_kept(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    serve(monkeypatch, make_archive())

    with pytest.raises(InstallError, match="doesn't match its pinned digest"):
        install_blender.install(VERSION, "0" * 64, tmp_path / "into", tmp_path / "keep")

    assert list((tmp_path / "keep").iterdir()) == []
    assert not (tmp_path / "into" / "blender-4.5.0-linux-x64").exists()


def test_without_an_archives_folder_nothing_is_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    serve(monkeypatch, content)

    binary = install_blender.install(VERSION, hashlib.sha256(content).hexdigest(), tmp_path / "into", None)

    assert binary.read_bytes() == b"binary"
    assert [path.name for path in (tmp_path / "into").iterdir()] == ["blender-4.5.0-linux-x64"]
