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
import zipfile
import urllib.error
import install_blender

from pathlib import Path
from http import HTTPStatus
from lib.versions import Version
from email.message import Message
from lib.downloads import RETRY_DELAYS
from lib.native import PLATFORMS, Platform
from lib.blender import LATEST, DIGESTS, MINIMUM
from install_blender import (
    SOURCES, EXECUTABLES, InstallError, archive_name, archive_urls, pinned_digest, checksums_url, expected_digest,
)


LINUX = PLATFORMS["linux-x64"]
WINDOWS = PLATFORMS["windows-x64"]
RELEASE_FOLDER = "https://download.blender.org/release/Blender4.5"
CHECKSUMS = "aaa  blender-4.5.0-macos-arm64.dmg\nbbb  blender-4.5.0-linux-x64.tar.xz\n"


def test_downloads_come_from_the_versions_release_folder() -> None:
    assert archive_urls(Version(4, 5, 0), LINUX)[1] == f"{RELEASE_FOLDER}/blender-4.5.0-linux-x64.tar.xz"
    assert checksums_url(Version(4, 5, 0)) == f"{RELEASE_FOLDER}/blender-4.5.0.sha256"


def test_each_system_has_its_archive_and_executable() -> None:
    assert archive_name(Version(4, 5, 0), PLATFORMS["macos-arm64"]) == "blender-4.5.0-macos-arm64.dmg"
    assert archive_name(Version(4, 5, 0), WINDOWS) == "blender-4.5.0-windows-x64.zip"
    assert {target.system for target in PLATFORMS.values()} == set(EXECUTABLES)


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


def test_every_source_serves_the_same_release_layout() -> None:
    assert archive_urls(VERSION, LINUX) == [f"{source}/Blender4.5/{ARCHIVE}" for source in SOURCES]


def serve(
    monkeypatch: pytest.MonkeyPatch,
    content: bytes,
    refused: int = 0,
    damaged: int = 0,
    platform: Platform = LINUX,
) -> list[tuple[str, object]]:
    urls = archive_urls(VERSION, platform)
    requested: list[tuple[str, object]] = []

    # The first `refused` sources refuse the request, and the `damaged` sources after them serve the wrong bytes.
    def fake_open(url: str, retry_delays: object = None) -> io.BytesIO:
        requested.append((url, retry_delays))
        position = urls.index(url)

        if position < refused:
            raise urllib.error.HTTPError(url, HTTPStatus.FORBIDDEN, "forbidden", Message(), None)

        return io.BytesIO(b"damaged" if position < refused + damaged else content)

    monkeypatch.setattr(install_blender, "open_url", fake_open)

    return requested


def requested_urls(requested: list[tuple[str, object]]) -> list[str]:
    return [url for url, _ in requested]


def test_every_installed_version_has_a_pinned_digest() -> None:
    assert set(DIGESTS) == {MINIMUM, LATEST}

    for digests in DIGESTS.values():
        assert set(digests) <= set(PLATFORMS)
        assert all(len(digest) == len(hashlib.sha256().hexdigest()) for digest in digests.values())


def test_a_platform_without_a_build_is_refused() -> None:
    assert pinned_digest(LATEST, LINUX) == DIGESTS[LATEST]["linux-x64"]

    with pytest.raises(InstallError, match="has no macos-x64 build"):
        pinned_digest(LATEST, PLATFORMS["macos-x64"])


def test_a_download_is_checked_and_kept_in_the_archives_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    requested = serve(monkeypatch, content)

    binary = install_blender.install(
        VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep",
    )

    assert binary.read_bytes() == b"binary"
    assert requested_urls(requested) == archive_urls(VERSION, LINUX)[:1]
    assert (tmp_path / "keep" / ARCHIVE).read_bytes() == content


def test_a_kept_archive_is_used_without_a_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / ARCHIVE).write_bytes(content)
    requested = serve(monkeypatch, b"")

    binary = install_blender.install(
        VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep",
    )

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

    install_blender.install(VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert requested_urls(requested) == archive_urls(VERSION, LINUX)[:1]
    assert (tmp_path / "keep" / ARCHIVE).read_bytes() == content


def test_a_refused_source_falls_back_to_the_next(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    requested = serve(monkeypatch, content, refused=2)

    binary = install_blender.install(
        VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep",
    )

    assert binary.read_bytes() == b"binary"
    assert requested_urls(requested) == archive_urls(VERSION, LINUX)[:3]


def test_a_source_that_serves_the_wrong_archive_falls_back_to_the_next(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    content = make_archive()
    requested = serve(monkeypatch, content, damaged=1)

    install_blender.install(VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert requested_urls(requested) == archive_urls(VERSION, LINUX)[:2]
    assert (tmp_path / "keep" / ARCHIVE).read_bytes() == content


def test_only_the_last_source_is_retried(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    requested = serve(monkeypatch, content, refused=len(SOURCES) - 1)

    install_blender.install(VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", tmp_path / "keep")

    assert [delays for _, delays in requested] == [()] * (len(SOURCES) - 1) + [RETRY_DELAYS]


def test_every_source_failing_names_each_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    serve(monkeypatch, make_archive(), refused=len(SOURCES))

    with pytest.raises(InstallError, match="couldn't be downloaded from any source") as error:
        install_blender.install(VERSION, LINUX, "0" * 64, tmp_path / "into", tmp_path / "keep")

    assert all(url in str(error.value) for url in archive_urls(VERSION, LINUX))


def test_a_download_that_does_not_match_is_refused_and_not_kept(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    serve(monkeypatch, make_archive())

    with pytest.raises(InstallError, match="doesn't match its pinned digest"):
        install_blender.install(VERSION, LINUX, "0" * 64, tmp_path / "into", tmp_path / "keep")

    assert list((tmp_path / "keep").iterdir()) == []
    assert not (tmp_path / "into" / "blender-4.5.0-linux-x64").exists()


def test_without_an_archives_folder_nothing_is_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = make_archive()
    serve(monkeypatch, content)

    binary = install_blender.install(VERSION, LINUX, hashlib.sha256(content).hexdigest(), tmp_path / "into", None)

    assert binary.read_bytes() == b"binary"
    assert [path.name for path in (tmp_path / "into").iterdir()] == ["blender-4.5.0-linux-x64"]


def test_a_windows_build_is_extracted_from_its_zip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as bundle:
        bundle.writestr("blender-4.5.0-windows-x64/blender.exe", "binary")

    content = buffer.getvalue()
    serve(monkeypatch, content, platform=WINDOWS)

    binary = install_blender.install(VERSION, WINDOWS, hashlib.sha256(content).hexdigest(), tmp_path / "into", None)

    assert binary == tmp_path / "into" / "blender-4.5.0-windows-x64" / "blender.exe"
    assert binary.read_bytes() == b"binary"
