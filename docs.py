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


import os
import sys
import argparse
import tempfile

from pathlib import Path
from lib.blender import MINIMUM
from lib.versions import VersionError
from lib.project import ProjectError, load_project
from lib.native import host_platform, project_platforms
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from package import PackageError, package, current_build
from lib.docs import DocsError, docs_document, docs_reference


OUTPUT = Path("dist") / "docs.json"


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            f"Write the operators, panels, menus, settings, preferences and keymaps the extension registers to "
            f"{OUTPUT.as_posix()}, for its documentation."
        ),
    )
    parser.add_argument(
        "--version", help="A prerelease's version, which the reference is for instead of the manifest's.",
    )

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()
    blender = os.environ.get("BLENDER_MIN")

    if not blender:
        print(f"docs: set BLENDER_MIN to Blender {MINIMUM}", file=sys.stderr)

        return USAGE_ERROR

    try:
        project = load_project()

        if project.extension_id is None:
            raise ProjectError(f"{project.root.name} is not an extension")

        host = host_platform()

        if project.platforms and host not in project_platforms(project):
            raise ProjectError(f"ext.toml doesn't list this machine's platform, {host.name}")

        build = current_build(project, arguments.version, None)

        with tempfile.TemporaryDirectory() as directory:
            archive = package(project, [host] if project.platforms else [], build, Path(directory))
            reference = docs_reference(blender, archive, project.extension_id)

        output = project.root / OUTPUT
        output.parent.mkdir(exist_ok=True)
        output.write_text(docs_document(project.extension_id, str(build.version), reference), encoding="utf-8")
        print(OUTPUT.as_posix())
    except (ProjectError, PackageError, VersionError, DocsError) as error:
        print(f"docs: {error}", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
