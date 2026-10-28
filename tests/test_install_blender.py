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

from lib.versions import Version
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
