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

from install_slangc import InstallError, archive_url, release_url, check_version, expected_digest


RELEASE = "https://github.com/shader-slang/slang/releases/download/v2026.18.2"
ARCHIVE = "slang-2026.18.2-linux-x86_64-glibc-2.28.tar.gz"


def test_downloads_come_from_the_versions_release() -> None:
    assert archive_url("2026.18.2") == f"{RELEASE}/{ARCHIVE}"
    assert release_url("2026.18.2") == "https://api.github.com/repos/shader-slang/slang/releases/tags/v2026.18.2"


def test_the_linux_archives_digest_is_picked_out() -> None:
    release: dict[str, object] = {
        "assets": [
            {"name": "slang-2026.18.2-linux-x86_64.tar.gz", "digest": "sha256:aaa"},
            {"name": ARCHIVE, "digest": "sha256:bbb"},
        ],
    }

    assert expected_digest(release, ARCHIVE) == "bbb"

    with pytest.raises(InstallError, match="isn't in Slang's published release"):
        expected_digest(release, "slang-2026.18.2-windows-x86_64.zip")


def test_an_asset_without_a_sha256_digest_is_refused() -> None:
    for digest in (None, "sha512:ccc"):
        with pytest.raises(InstallError, match="no SHA-256 digest"):
            expected_digest({"assets": [{"name": ARCHIVE, "digest": digest}]}, ARCHIVE)


def test_only_release_versions_are_accepted() -> None:
    for version in ("2026.20", "2026.18.2", "2026.12.0.1"):
        check_version(version)

    for version in ("v2026.18.2", "2026", "2026.18.2/../x", "latest"):
        with pytest.raises(InstallError, match="must be a Slang release version"):
            check_version(version)
