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
import json
import pytest
import hashlib
import tarfile
import urllib.error
import install_slangc

from pathlib import Path
from http import HTTPStatus
from lib import github_releases
from lib.native import PLATFORMS
from email.message import Message
from install_slangc import BUILDS, InstallError, archive_name, check_version
from lib.github_releases import ReleaseAsset, ReleaseError, download_url, release_url, release_asset


RELEASE = "https://github.com/shader-slang/slang/releases/download/v2026.18.2"
LINUX = PLATFORMS["linux-x64"]
ARCHIVE = "slang-2026.18.2-linux-x86_64-glibc-2.28.tar.gz"
ASSET_URL = "https://api.github.com/repos/shader-slang/slang/releases/assets/2"


def archive_url(version: str) -> str:
    return download_url(install_slangc.REPOSITORY, f"v{version}", ARCHIVE)


def slang_release_url(version: str) -> str:
    return release_url(install_slangc.REPOSITORY, f"v{version}")


def test_downloads_come_from_the_versions_release() -> None:
    assert archive_url("2026.18.2") == f"{RELEASE}/{ARCHIVE}"
    assert slang_release_url("2026.18.2") == "https://api.github.com/repos/shader-slang/slang/releases/tags/v2026.18.2"


def test_every_platform_has_a_build() -> None:
    assert set(BUILDS) == set(PLATFORMS)
    assert archive_name("2026.18.2", LINUX) == ARCHIVE
    assert archive_name("2026.18.2", PLATFORMS["macos-arm64"]) == "slang-2026.18.2-macos-aarch64.tar.gz"
    assert archive_name("2026.18.2", PLATFORMS["windows-x64"]) == "slang-2026.18.2-windows-x86_64.tar.gz"


def test_the_linux_archives_digest_and_api_address_are_picked_out() -> None:
    release: dict[str, object] = {
        "assets": [
            {"name": "slang-2026.18.2-linux-x86_64.tar.gz", "digest": "sha256:aaa", "url": "elsewhere"},
            {"name": ARCHIVE, "digest": "sha256:bbb", "url": ASSET_URL},
        ],
    }

    assert release_asset(release, ARCHIVE, "Slang") == ReleaseAsset("bbb", ASSET_URL)

    with pytest.raises(ReleaseError, match="isn't in Slang's published release"):
        release_asset(release, "slang-2026.18.2-windows-x86_64.zip", "Slang")


def test_an_asset_without_a_sha256_digest_is_refused() -> None:
    for digest in (None, "sha512:ccc"):
        with pytest.raises(ReleaseError, match="no SHA-256 digest"):
            release_asset({"assets": [{"name": ARCHIVE, "digest": digest, "url": ASSET_URL}]}, ARCHIVE, "Slang")


def test_an_asset_without_an_api_address_is_refused() -> None:
    with pytest.raises(ReleaseError, match="no API address"):
        release_asset({"assets": [{"name": ARCHIVE, "digest": "sha256:bbb"}]}, ARCHIVE, "Slang")


def test_only_release_versions_are_accepted() -> None:
    for version in ("2026.20", "2026.18.2", "2026.12.0.1"):
        check_version(version)

    for version in ("v2026.18.2", "2026", "2026.18.2/../x", "latest"):
        with pytest.raises(InstallError, match="must be a Slang release version"):
            check_version(version)


def make_archive() -> bytes:
    buffer = io.BytesIO()

    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        member = tarfile.TarInfo("bin/slangc")
        member.size = len(b"binary")
        tar.addfile(member, io.BytesIO(b"binary"))

    return buffer.getvalue()


def serve(
    monkeypatch: pytest.MonkeyPatch,
    content: bytes,
    broken: set[str],
    digest: str | None = None,
) -> list[tuple[str, dict[str, str] | None]]:
    published = digest or hashlib.sha256(content).hexdigest()
    release = {"assets": [{"name": ARCHIVE, "digest": f"sha256:{published}", "url": ASSET_URL}]}
    requested: list[tuple[str, dict[str, str] | None]] = []

    def fake_open_url(url: str, headers: dict[str, str] | None = None, retry_delays: object = None) -> io.BytesIO:
        requested.append((url, headers))

        if url in broken:
            raise urllib.error.HTTPError(url, HTTPStatus.GATEWAY_TIMEOUT, "timeout", Message(), None)

        return io.BytesIO(json.dumps(release).encode() if url == slang_release_url("2026.18.2") else content)

    monkeypatch.setattr(github_releases, "open_url", fake_open_url)
    monkeypatch.setenv(github_releases.TOKEN_VARIABLE, "token")

    return requested


def test_the_archive_comes_from_the_release_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    requested = serve(monkeypatch, make_archive(), broken=set())

    folder = install_slangc.install("2026.18.2", LINUX, tmp_path)

    assert (folder / "slangc").read_bytes() == b"binary"
    assert [url for url, _ in requested] == [slang_release_url("2026.18.2"), archive_url("2026.18.2")]


def test_a_failed_release_download_falls_back_to_the_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    requested = serve(monkeypatch, make_archive(), broken={archive_url("2026.18.2")})

    folder = install_slangc.install("2026.18.2", LINUX, tmp_path)

    assert (folder / "slangc").read_bytes() == b"binary"
    assert requested[1:] == [(archive_url("2026.18.2"), None), (ASSET_URL, {"Accept": "application/octet-stream"})]


def test_only_the_release_request_sends_the_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    requested = serve(monkeypatch, make_archive(), broken={archive_url("2026.18.2")})

    install_slangc.install("2026.18.2", LINUX, tmp_path)

    assert requested[0] == (slang_release_url("2026.18.2"), {"Authorization": "Bearer token"})
    assert not any(headers and "Authorization" in headers for _, headers in requested[1:])


def test_an_archive_from_either_download_is_checked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    serve(monkeypatch, make_archive(), broken={archive_url("2026.18.2")}, digest="0" * 64)

    with pytest.raises(ReleaseError, match="doesn't match the digest GitHub publishes"):
        install_slangc.install("2026.18.2", LINUX, tmp_path)
