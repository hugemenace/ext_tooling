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
import zipfile
import argparse
import tempfile

from pathlib import Path
from lib.archives import extract_archive
from lib.native import Platform, host_platform
from lib.project import ProjectError, load_project
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.cargo_tools import CARGO_TOOLS, CargoTool, archive_folder
from lib.github_releases import ReleaseError, download_release_file


class InstallError(Exception):
    pass


def install(tool: CargoTool, target: Platform, directory: Path) -> Path:
    file_name = tool.archives.get(target.name)

    if file_name is None:
        raise InstallError(
            f"{tool.name} publishes no {target.name} build. Build it from source with `{tool.source_install}`, "
            "which puts it in cargo's bin folder",
        )

    folder = directory / f"{tool.name}-{tool.version}"
    executable = folder / archive_folder(file_name) / target.executable(tool.name)

    if executable.is_file():
        return executable.parent

    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / file_name
        download_release_file(tool.repository, tool.tag, file_name, tool.name, archive)
        extract_archive(archive, folder)

    if not executable.is_file():
        raise InstallError(f"{file_name} has no {tool.name} executable at the expected path")

    return executable.parent


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install this machine's builds of the pinned cargo-audit and cargo-about, and print each folder.",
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
        target = host_platform()
    except ProjectError as error:
        print(f"install_cargo_tools: {error}", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)

    failed = False

    # If one tool has no build for this platform, the other tools are still installed.
    for tool in CARGO_TOOLS:
        try:
            print(install(tool, target, directory))
        except (InstallError, ReleaseError, OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
            print(f"install_cargo_tools: {error}", file=sys.stderr)
            failed = True

    return FAILURE if failed else SUCCESS


if __name__ == "__main__":
    sys.exit(main())
