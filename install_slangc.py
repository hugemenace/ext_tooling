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


import re
import sys
import tarfile
import argparse
import tempfile

from pathlib import Path
from lib.native import host_platform
from lib.project import ProjectError, load_project
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.github_releases import ReleaseError, download_release_file


REPOSITORY = "shader-slang/slang"
PROJECT = "Slang"
PLATFORM = "linux-x64"

# Slang's release tags have two to four numbers, such as `v2026.20` and `v2026.12.0.1`.
VERSION_PATTERN = re.compile(r"\d+(\.\d+){1,3}")


class InstallError(Exception):
    pass


def check_version(version: str) -> None:
    if VERSION_PATTERN.fullmatch(version) is None:
        raise InstallError(f"'slangc' must be a Slang release version such as 2026.18.2, not '{version}'")


# The build for glibc 2.28 is about a third of the size of the default Linux build.
def archive_name(version: str) -> str:
    return f"slang-{version}-linux-x86_64-glibc-2.28.tar.gz"


def install(version: str, directory: Path) -> Path:
    folder = directory / f"slang-{version}"
    binary = folder / "bin" / "slangc"

    if binary.is_file():
        return binary.parent

    file_name = archive_name(version)

    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / file_name
        download_release_file(REPOSITORY, f"v{version}", file_name, PROJECT, archive)

        with tarfile.open(archive) as tar:
            tar.extractall(folder, filter="data")

    if not binary.is_file():
        raise InstallError(f"{file_name} has no slangc executable at the expected path")

    return binary.parent


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install the Linux build of the Slang compiler that ext.toml pins, and print its bin folder.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", help="The folder to install into. A build already there is reused.")
    action.add_argument("--needed", action="store_true", help="Print whether ext.toml pins a slangc version.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    try:
        version = load_project().slangc
    except ProjectError as error:
        print(f"install_slangc: {error}", file=sys.stderr)

        return USAGE_ERROR

    if arguments.needed:
        print(str(version is not None).lower())

        return SUCCESS

    if version is None:
        print("install_slangc: ext.toml does not pin a slangc version", file=sys.stderr)

        return USAGE_ERROR

    try:
        check_version(version)
    except InstallError as error:
        print(f"install_slangc: {error}", file=sys.stderr)

        return USAGE_ERROR

    try:
        supported = host_platform().name == PLATFORM
    except ProjectError:
        supported = False

    if not supported:
        print(f"install_slangc: only the {PLATFORM} build installs this way", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)

    try:
        print(install(version, directory))
    except (InstallError, ReleaseError, OSError, ValueError, tarfile.TarError) as error:
        print(f"install_slangc: {error}", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
