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
import stat
import argparse
import subprocess

from pathlib import Path
from lib.stubs import patch_stubs
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.project import Project, ProjectError, load_project


# If `.venv` and CI use different Python versions, a check can pass in one and fail in the other. For
# example, before 3.14 an annotation is evaluated when its function is defined, so an annotation that
# names something missing fails only there. `test_bootstrap.py` checks that CI sets up this version.
PYTHON = (3, 14)

# Everyone can run the hook and only the owner can write to it, which is the usual mode for a script.
HOOK_MODE = stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH


def run(command: list[str], cwd: Path) -> None:
    print(f"$ {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def python_version(python: str) -> tuple[int, int]:
    output = subprocess.run(
        [python, "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    major, minor = output.split()

    return int(major), int(minor)


def install_hook(project: Project) -> Path:
    hooks = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks"],
        cwd=project.root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    hook = project.root / hooks / "commit-msg"
    python = project.venv_executable("python").relative_to(project.root).as_posix()
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f'#!/bin/sh\nexec {python} "{project.tooling_path}/commit_msg.py" "$1"\n', encoding="utf-8")
    os.chmod(hook, HOOK_MODE)

    return hook


def bootstrap(project: Project, python: str, recreate: bool) -> None:
    if (project.root / ".gitmodules").is_file():
        run(["git", "submodule", "update", "--init", "--recursive"], project.root)

    venv = project.root / ".venv"
    venv_python = project.venv_executable("python")

    # If `.venv` was made with another Python version, it is made again with this one.
    if venv_python.is_file() and python_version(str(venv_python)) != PYTHON:
        recreate = True

    if recreate or not venv.is_dir():
        run([python, "-m", "venv", "--clear", str(venv)], project.root)

    # A package built from source runs its own build code, so only wheels are
    # installed. Each wheel must match a hash that `pin_requirements.py` wrote.
    requirements = project.tooling / "requirements-dev.txt"
    install = ["install", "--only-binary", ":all:", "--require-hashes", "-r", str(requirements)]
    run([str(venv_python), "-m", "pip", *install], project.root)

    if not patch_stubs(venv):
        print("bootstrap: the bpy stubs weren't found, so Context's properties are left unpatched", file=sys.stderr)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Set up the development environment in .venv.")
    parser.add_argument("--python", default=sys.executable, help="The interpreter to create .venv with.")
    parser.add_argument("--recreate", action="store_true", help="Delete and recreate .venv.")
    parser.add_argument("--hook", action="store_true", help="Install the commit-msg hook that checks commit messages.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    try:
        project = load_project()
    except ProjectError as error:
        print(f"bootstrap: {error}", file=sys.stderr)

        return USAGE_ERROR

    version = python_version(arguments.python)

    if version != PYTHON:
        required = ".".join(str(part) for part in PYTHON)
        print(
            f"bootstrap: Python {required} is needed, {arguments.python} is {version[0]}.{version[1]}. "
            "Pass another interpreter with --python",
            file=sys.stderr,
        )

        return USAGE_ERROR

    try:
        bootstrap(project, arguments.python, arguments.recreate)
    except subprocess.CalledProcessError as error:
        print(f"bootstrap: command failed with exit code {error.returncode}", file=sys.stderr)

        return FAILURE

    if arguments.hook:
        print(f"Installed {install_hook(project)}")

    print(f"Ready: {project.root / '.venv'} is set up.")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
