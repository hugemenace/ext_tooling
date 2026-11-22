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
import re
import sys
import pytest
import subprocess

from pathlib import Path
from sync import write_text
from bootstrap import PYTHON, install_hooks
from lib.exit_codes import SUCCESS, USAGE_ERROR
from lib.project import TOOLING_DIRECTORY, Project, load_project


WORKFLOW = TOOLING_DIRECTORY / ".github" / "workflows" / "ci.yml"
PYTHON_VERSION = re.compile(r'python-version: "(?P<version>[^"]+)"')


def test_ci_sets_up_the_python_version_bootstrap_requires() -> None:
    versions = [match.group("version") for match in PYTHON_VERSION.finditer(WORKFLOW.read_text("utf-8"))]

    assert versions == [".".join(str(part) for part in PYTHON)]


@pytest.fixture
def project(tmp_path: Path) -> Project:
    write_text(tmp_path / "ext.toml", 'year = 2026\nname = "Demo"\ntagline = "A demo"\n')
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)

    return load_project(tmp_path)


def run_bootstrap(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(TOOLING_DIRECTORY / "bootstrap.py"), *arguments]

    return subprocess.run(command, cwd=root, capture_output=True, text=True)


def test_hooks_check_formatting_and_commit_messages(project: Project) -> None:
    write_text(project.venv_executable("python"), "")
    hooks = install_hooks(project)
    contents = {hook.name: hook.read_text(encoding="utf-8") for hook in hooks}

    assert all(hook.parent == project.root / ".git" / "hooks" and os.access(hook, os.X_OK) for hook in hooks)
    assert '/format.py" --staged' in contents["pre-commit"]
    assert '/commit_msg.py" "$1"' in contents["commit-msg"]


# The Python in `.venv` here is an empty file, so the run fails if bootstrap.py runs the setup.
def test_hook_only_installs_the_hooks(project: Project) -> None:
    write_text(project.venv_executable("python"), "")
    result = run_bootstrap(project.root, "--hook")

    assert result.returncode == SUCCESS
    assert "pip" not in result.stdout
    assert (project.root / ".git" / "hooks" / "pre-commit").is_file()


def test_hook_needs_venv_set_up(project: Project) -> None:
    result = run_bootstrap(project.root, "--hook")

    assert result.returncode == USAGE_ERROR
    assert "run bootstrap.py without --hook first" in result.stderr
    assert not (project.root / ".git" / "hooks" / "pre-commit").exists()


def test_hook_cannot_be_combined_with_setup_options(project: Project) -> None:
    assert run_bootstrap(project.root, "--hook", "--recreate").returncode != SUCCESS
