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


import sys
import shutil
import hashlib
import tarfile
import argparse
import tempfile
import urllib.request

from pathlib import Path
from lib.versions import Version
from http.client import HTTPResponse
from lib.native import host_platform
from lib.blender import LATEST, MINIMUM
from concurrent.futures import ThreadPoolExecutor
from lib.project import ProjectError, load_project
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR


RELEASES = "https://download.blender.org/release"
PLATFORM = "linux-x64"

# download.blender.org refuses Python's default user agent.
USER_AGENT = "hugemenace-ext-tooling"
VARIABLES = {"BLENDER_MIN": MINIMUM, "BLENDER_LATEST": LATEST}


class InstallError(Exception):
    pass


def build_name(version: Version) -> str:
    return f"blender-{version}-{PLATFORM}"


def archive_url(version: Version) -> str:
    return f"{RELEASES}/Blender{version.major}.{version.minor}/{build_name(version)}.tar.xz"


def checksums_url(version: Version) -> str:
    return f"{RELEASES}/Blender{version.major}.{version.minor}/blender-{version}.sha256"


def expected_digest(checksums: str, file_name: str) -> str:
    for line in checksums.splitlines():
        digest, _, name = line.partition(" ")

        if name.strip() == file_name:
            return digest

    raise InstallError(f"{file_name} isn't in Blender's published checksums")


def install(version: Version, directory: Path) -> Path:
    binary = directory / build_name(version) / "blender"

    if binary.is_file():
        return binary

    file_name = f"{build_name(version)}.tar.xz"

    with _open(checksums_url(version)) as response:
        expected = expected_digest(response.read().decode("utf-8"), file_name)

    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / file_name
        print(f"Downloading {archive_url(version)}", file=sys.stderr, flush=True)

        with _open(archive_url(version)) as response, archive.open("wb") as file:
            shutil.copyfileobj(response, file)

        with archive.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise InstallError(f"{file_name} doesn't match Blender's published checksum")

        with tarfile.open(archive) as tar:
            tar.extractall(directory, filter="data")

    if not binary.is_file():
        raise InstallError(f"{file_name} has no blender executable at the expected path")

    return binary


def _open(url: str) -> HTTPResponse:
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}))


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install the Linux builds of the minimum and latest Blender, and print their variables.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", help="The folder to install into. Builds already there are reused.")
    action.add_argument("--needed", action="store_true", help="Print whether this repository's checks need Blender.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    if arguments.needed:
        try:
            print(str(load_project().needs_blender).lower())
        except ProjectError as error:
            print(f"install_blender: {error}", file=sys.stderr)

            return USAGE_ERROR

        return SUCCESS

    try:
        supported = host_platform().name == PLATFORM
    except ProjectError:
        supported = False

    if not supported:
        print(f"install_blender: only {PLATFORM} builds install this way; get others from blender.org", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    versions = list(VARIABLES.values())

    try:
        with ThreadPoolExecutor() as executor:
            binaries = list(executor.map(install, versions, [directory] * len(versions)))
    except (InstallError, OSError, tarfile.TarError) as error:
        print(f"install_blender: {error}", file=sys.stderr)

        return FAILURE

    for name, binary in zip(VARIABLES, binaries):
        print(f"{name}={binary}")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
