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
import textwrap
import threading
import subprocess

from pathlib import Path
from lib.blender import MINIMUM
from dataclasses import dataclass
from collections.abc import Callable
from lib.changelog import latest_version
from concurrent.futures import ThreadPoolExecutor
from lib.native import host_platform, project_platforms
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from package import PackageError, package, current_build
from lib.commits import latest_stable_tag, remote_stable_tags
from lib.smoke import SmokeError, smoke_test, theme_smoke_test
from lib.project import Project, ProjectError, load_project, submodule_paths
from lib.cargo_tools import CARGO_AUDIT, CargoToolError, tool_command, audit_command
from lib.versions import (
    Version, VersionError, cargo_version, parse_version, manifest_version, metadata_version, cargo_lock_version,
    cargo_package_name,
)


BLENDERS = {"BLENDER_MIN": f"Blender {MINIMUM}", "BLENDER_LATEST": "the latest Blender release"}
LABELS = {"pass": "pass", "fail": "FAIL", "skip": "skip", "note": "note"}

# The `tests` and `smoke` checks start Blender, which can use the GPU, and a crate's tests can run on
# the GPU. If two of these checks run at once, the GPU can run out of memory, so they run one at a time.
GPU_CHECKS = frozenset({"tests", "rust", "smoke"})
GPU_LOCK = threading.Lock()

# `pytest` exits with 5 if it finds no tests, which is not treated as a failure.
PYTEST_NO_TESTS = 5


@dataclass(frozen=True)
class Outcome:
    status: str
    detail: str = ""


def check_sync(project: Project) -> Outcome:
    return _commands(project.root, [[sys.executable, str(project.tooling / "sync.py"), "--check"]])


def check_format(project: Project) -> Outcome:
    return _commands(project.root, [[sys.executable, str(project.tooling / "format.py"), "--check"]])


def check_ruff(project: Project) -> Outcome:
    return _commands(project.root, [[_venv_tool(project, "ruff"), "check", "--quiet"]])


def check_types(project: Project) -> Outcome:
    return _commands(project.root, [[_venv_tool(project, "basedpyright")]])


def check_tests(project: Project) -> Outcome:
    if not (project.root / "tests").is_dir():
        return Outcome("skip", "no tests folder")

    command = [_venv_tool(project, "python"), "-m", "pytest", "tests", "--quiet"]
    result = subprocess.run(
        command, cwd=project.root, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )

    if result.returncode == PYTEST_NO_TESTS:
        return Outcome("skip", "no tests collected")

    if result.returncode != 0:
        return Outcome("fail", _output(command, result))

    return Outcome("pass", result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "")


def check_rust(project: Project) -> Outcome:
    if not project.all_crates:
        return Outcome("skip", "no crates in ext.toml")

    # A crate can embed files that `pre_build` writes and git does not track, so `pre_build` runs before cargo.
    if project.pre_build is not None:
        built = _commands(project.root, [[sys.executable, str(project.root / project.pre_build)]])

        if built.status == "fail":
            return built

    try:
        audit = audit_command(tool_command(CARGO_AUDIT))
    except CargoToolError as error:
        return Outcome("fail", str(error))

    # With `--locked`, cargo fails rather than choose crate versions that `Cargo.lock` does not pin.
    commands = [
        ["cargo", "fmt", "--check"],
        ["cargo", "clippy", "--locked", "--all-targets", "--quiet", "--", "--deny", "warnings"],
        ["cargo", "test", "--locked", "--no-default-features", "--quiet"],
        audit,
    ]
    outcomes = [_commands(project.root / crate, commands) for crate in project.all_crates]
    failures = [outcome.detail for outcome in outcomes if outcome.status == "fail"]

    return Outcome("fail", "\n".join(failures)) if failures else Outcome("pass")


def check_versions(project: Project) -> Outcome:
    try:
        sources = version_sources(project)
    except (OSError, VersionError) as error:
        return Outcome("fail", str(error))

    if not sources:
        return Outcome("skip", "nothing carries a version yet")

    versions = {version for _, version in sources}

    if len(versions) == 1:
        return Outcome("pass", str(versions.pop()))

    return Outcome("fail", "\n".join(f"{version}  {source}" for source, version in sources))


def version_sources(project: Project) -> list[tuple[str, Version]]:
    sources: list[tuple[str, Version]] = []
    manifest = project.root / "blender_manifest.toml"

    if manifest.is_file():
        sources.append(("blender_manifest.toml", manifest_version(_read(manifest))))

    if project.is_addon:
        sources.append(("METADATA in __init__.py", metadata_version(_read(project.root / "__init__.py"))))

    for crate in project.crates:
        cargo = _read(project.root / crate / "Cargo.toml")
        lock = project.root / crate / "Cargo.lock"
        sources.append((f"{crate}/Cargo.toml", cargo_version(cargo)))

        if lock.is_file():
            sources.append((f"{crate}/Cargo.lock", cargo_lock_version(_read(lock), cargo_package_name(cargo))))

    changelog = project.root / "CHANGELOG.md"
    changelog_version = latest_version(_read(changelog)) if changelog.is_file() else None

    if changelog_version is not None:
        sources.append(("CHANGELOG.md", changelog_version))

    tag = latest_stable_tag(project.root)

    if tag is not None:
        sources.append((f"the {tag} tag", parse_version(tag)))

    return sources


def check_smoke(project: Project) -> Outcome:
    extension_id = project.extension_id

    if extension_id is None:
        return Outcome("skip", "not an extension")

    blenders = [(name, os.environ.get(name, "")) for name in BLENDERS]
    missing = [name for name, path in blenders if not path]

    if missing:
        wanted = " and ".join(f"{name} to {BLENDERS[name]}" for name in missing)

        return Outcome("fail", f"Set {wanted}, or pass --skip smoke")

    try:
        host = host_platform()
        platforms = [host] if project.platforms else []

        if project.platforms and host not in project_platforms(project):
            return Outcome("fail", f"ext.toml doesn't list this machine's platform, {host.name}")

        with tempfile.TemporaryDirectory() as directory:
            archive = package(project, platforms, current_build(project, None, None), Path(directory))

            with ThreadPoolExecutor() as executor:
                paths = [path for _, path in blenders]
                test = theme_smoke_test if project.is_theme else smoke_test
                results = list(executor.map(test, paths, [archive] * len(paths), [extension_id] * len(paths)))
    except (ProjectError, PackageError, VersionError, SmokeError) as error:
        return Outcome("fail", str(error))

    problems = [f"{result.blender}: {problem}" for result in results for problem in result.problems]

    if problems:
        return Outcome("fail", "\n".join(problems))

    versions = " and ".join(result.blender for result in results)

    if project.is_theme:
        return Outcome("pass", f"Blender {versions}, the theme applied")

    return Outcome("pass", f"Blender {versions}, {results[0].preferences} preferences round-tripped")


# A submodule behind its latest release is a note, not a failure,
# so a new release never fails another repository's checks.
def check_submodules(project: Project) -> Outcome:
    pinned: list[str] = []
    behind: list[str] = []

    for path in submodule_paths(project.root):
        directory = project.root / path
        tag = latest_stable_tag(directory) if (directory / ".git").exists() else None
        remote = remote_stable_tags(directory) if tag is not None else None

        if tag is None or remote is None:
            return Outcome("skip", f"could not read the releases of {path}")

        latest = max([tag, *remote], key=parse_version)
        pinned.append(f"{path} {tag}")

        if latest != tag:
            behind.append(f"{path} {tag} is behind {latest}")

    if not pinned:
        return Outcome("skip", "no submodules")

    return Outcome("note", ", ".join(behind)) if behind else Outcome("pass", ", ".join(pinned))


CHECKS: dict[str, Callable[[Project], Outcome]] = {
    "sync": check_sync,
    "format": check_format,
    "ruff": check_ruff,
    "types": check_types,
    "tests": check_tests,
    "rust": check_rust,
    "versions": check_versions,
    "smoke": check_smoke,
    "submodules": check_submodules,
}


def _commands(directory: Path, commands: list[list[str]]) -> Outcome:
    failures: list[str] = []

    for command in commands:
        try:
            result = subprocess.run(
                command, cwd=directory, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        except OSError as error:
            failures.append(f"$ {' '.join(command)}\n{error}")
            continue

        if result.returncode != 0:
            failures.append(_output(command, result))

    return Outcome("fail", "\n".join(failures)) if failures else Outcome("pass")


def _output(command: list[str], result: subprocess.CompletedProcess[str]) -> str:
    return f"$ {' '.join(command)}\n{(result.stdout + result.stderr).rstrip()}"


def _venv_tool(project: Project, name: str) -> str:
    path = project.venv_executable(name)

    if not path.is_file():
        raise ProjectError(f"{path.relative_to(project.root).as_posix()} is missing; run the bootstrap script first")

    return str(path)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _run(name: str, project: Project) -> Outcome:
    if name in GPU_CHECKS:
        with GPU_LOCK:
            return _checked(CHECKS[name], project)

    return _checked(CHECKS[name], project)


def _checked(check: Callable[[Project], Outcome], project: Project) -> Outcome:
    try:
        return check(project)
    except ProjectError as error:
        return Outcome("fail", str(error))


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run every check a release needs.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--only", help=f"Comma-separated checks to run, from: {', '.join(CHECKS)}.")
    choice.add_argument("--skip", help="Comma-separated checks to leave out.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()
    named = [name for value in (arguments.only, arguments.skip) if value for name in value.split(",")]
    unknown = [name for name in named if name not in CHECKS]

    if unknown:
        print(f"check: unknown checks: {', '.join(unknown)}", file=sys.stderr)

        return USAGE_ERROR

    if arguments.only:
        chosen = [name for name in CHECKS if name in named]
    else:
        chosen = [name for name in CHECKS if name not in named]

    if not chosen:
        print("check: every check was skipped", file=sys.stderr)

        return USAGE_ERROR

    try:
        project = load_project()
    except ProjectError as error:
        print(f"check: {error}", file=sys.stderr)

        return USAGE_ERROR

    width = max(len(name) for name in chosen)

    with ThreadPoolExecutor(max_workers=len(chosen)) as executor:
        futures = {name: executor.submit(_run, name, project) for name in chosen}
        failed = 0

        for name, future in futures.items():
            outcome = future.result()
            failed += outcome.status == "fail"
            prefix = f"{LABELS[outcome.status]}  "
            summary = "" if outcome.status == "fail" else outcome.detail
            print(f"{prefix}{name:<{width}}  {summary}".rstrip(), flush=True)

            if outcome.status == "fail":
                print(textwrap.indent(outcome.detail, " " * len(prefix)), flush=True)

    if failed:
        print(f"\n{failed} of {len(chosen)} checks failed", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
