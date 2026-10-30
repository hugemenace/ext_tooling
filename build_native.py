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
import json
import shutil
import zipfile
import argparse
import tempfile
import subprocess

from pathlib import Path
from lib.exit_codes import SUCCESS, FAILURE
from lib.project import Project, ProjectError, load_project
from lib.native import Platform, binary_member, host_platform, native_crates, platform_named, project_platforms


BESIDE_PYTHON = Path(sys.executable).with_name("maturin.exe" if sys.platform == "win32" else "maturin")
MATURIN = str(BESIDE_PYTHON) if BESIDE_PYTHON.is_file() else shutil.which("maturin") or "maturin"


class BuildError(Exception):
    pass


def build_crate(crate: Path, target: Platform) -> Path:
    with tempfile.TemporaryDirectory() as wheels:
        command = [MATURIN, "build", "--release", "--locked", "--target", target.rust_target, "--out", wheels]
        print(f"$ {' '.join(command)}  (in {crate})", flush=True)

        if subprocess.run(command, cwd=crate).returncode != 0:
            raise BuildError(f"maturin failed in {crate}")

        built = sorted(Path(wheels).glob("*.whl"))

        if len(built) != 1:
            raise BuildError(f"Expected one wheel from {crate}, found {len(built)}")

        return extract_binary(built[0], crate / target.binary_name)


# The binary is written beside the destination and renamed over it. A running Blender maps the binary it loaded
# from its file, so writing into that file would change code under it, and it would crash at its next call into
# code it had not run yet. A rename gives the destination a new file, and that Blender keeps the one it loaded.
def extract_binary(wheel: Path, destination: Path) -> Path:
    with zipfile.ZipFile(wheel) as archive:
        member = binary_member(archive.namelist())

        if member is None:
            raise BuildError(f"Expected exactly one _native module in {wheel.name}")

        # `.new` before the extension, so a file a failed write leaves behind is ignored like the binary itself.
        written = destination.with_suffix(f".new{destination.suffix}")
        written.write_bytes(archive.read(member))

    os.replace(written, destination)

    return destination


def run_pre_build(project: Project) -> None:
    if project.pre_build is None:
        return

    script = project.root / project.pre_build
    print(f"$ python {project.pre_build}", flush=True)

    if subprocess.run([sys.executable, str(script)], cwd=project.root).returncode != 0:
        raise BuildError(f"{project.pre_build} failed")


def build_matrix(project: Project, only: str | None) -> list[dict[str, str]]:
    if not native_crates(project):
        return []

    if only is not None:
        platform_named(only)

    chosen = [target for target in project_platforms(project) if only is None or target.name == only]

    return [{"platform": target.name, "runner": target.runner, "target": target.rust_target} for target in chosen]


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build each native crate and place _native-<platform> beside it.")
    parser.add_argument("--platform", help="The Blender platform to build for. Defaults to this machine's.")
    parser.add_argument(
        "--matrix",
        action="store_true",
        help="Print the CI build matrix for ext.toml's platforms as JSON, or only --platform's, and build nothing.",
    )

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    try:
        project = load_project()

        if arguments.matrix:
            print(json.dumps(build_matrix(project, arguments.platform)))

            return SUCCESS

        target = platform_named(arguments.platform) if arguments.platform else host_platform()
        crates = native_crates(project)

        if not crates:
            print("build_native: no crates listed in ext.toml", file=sys.stderr)

            return SUCCESS

        run_pre_build(project)

        for crate in crates:
            print(f"Built {build_crate(crate, target).relative_to(project.root).as_posix()}")
    except (ProjectError, BuildError) as error:
        print(f"build_native: {error}", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
