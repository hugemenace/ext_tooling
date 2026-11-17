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
import tarfile
import argparse
import tempfile

from pathlib import Path
from lib.native import host_platform
from lib.project import ProjectError, load_project
from lib.cargo_tools import CARGO_TOOLS, CargoTool
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.github_releases import ReleaseError, download_release_file


PLATFORM = "linux-x64"


class InstallError(Exception):
    pass


def install(tool: CargoTool, directory: Path) -> Path:
    folder = directory / f"{tool.name}-{tool.version}"
    executable = folder / tool.folder / tool.name

    if executable.is_file():
        return executable.parent

    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / tool.archive
        download_release_file(tool.repository, tool.tag, tool.archive, tool.name, archive)

        with tarfile.open(archive) as tar:
            tar.extractall(folder, filter="data")

    if not executable.is_file():
        raise InstallError(f"{tool.archive} has no {tool.name} executable at the expected path")

    return executable.parent


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install the Linux builds of cargo-audit and cargo-about that tooling pins, and print each folder.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", help="The folder to install into. A tool already there is reused.")
    action.add_argument("--needed", action="store_true", help="Print whether ext.toml lists any crates.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    if arguments.needed:
        try:
            print(str(bool(load_project().all_crates)).lower())
        except ProjectError as error:
            print(f"install_cargo_tools: {error}", file=sys.stderr)

            return USAGE_ERROR

        return SUCCESS

    try:
        supported = host_platform().name == PLATFORM
    except ProjectError:
        supported = False

    if not supported:
        print(f"install_cargo_tools: only the {PLATFORM} builds install this way", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)

    try:
        for tool in CARGO_TOOLS:
            print(install(tool, directory))
    except (InstallError, ReleaseError, OSError, ValueError, tarfile.TarError) as error:
        print(f"install_cargo_tools: {error}", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
