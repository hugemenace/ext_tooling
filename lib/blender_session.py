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
import json
import shutil
import zipfile
import subprocess

from typing import Any
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Mapping, Sequence

from .native import host_platform
from .packaging import is_included
from .blender_profile import REPOSITORY
from .project import ProjectError, load_project


SCENES = Path(__file__).resolve().with_name("blender_scenes.py")

# Each of these variables names a Blender executable to test with. A test that needs Blender skips if neither is set.
BLENDER_VARIABLES = ("BLENDER_MIN", "BLENDER_LATEST")
BLENDERS = [variable for variable in BLENDER_VARIABLES if os.environ.get(variable)]
SKIP_REASON = "Set BLENDER_MIN or BLENDER_LATEST to run the Blender tests"

# If this variable is set, each Blender run records the coverage of the installed extension. Its value
# is a folder holding the `coverage` package, and the data is written to the `data` folder beside it.
COVERAGE_VARIABLE = "EXT_TEST_COVERAGE"

# If this variable is set, each snapshot is rewritten from the run.
# Set it after a change to what a snapshot holds was made on purpose.
SNAPSHOT_VARIABLE = "EXT_UPDATE_SNAPSHOTS"

# These folders are never part of the extension, so the walk does not enter them.
SKIPPED_FOLDERS = {".git", ".venv", "target", "tests", "__pycache__", ".ruff_cache"}


class BlenderSessionError(Exception):
    pass


# `helpers` are the extension's own modules for its test scripts. Each one is imported in every script by its file name.
@dataclass(frozen=True)
class Session:
    blender: str
    profile: Path
    module: str
    helpers: tuple[Path, ...] = ()


# `errors` holds the error reports of the operators the script called, in order.
@dataclass(frozen=True)
class Outcome:
    results: dict[str, Any]
    errors: list[str]
    output: str


# The package script lists the files that git tracks, so it cannot package a working tree with uncommitted files. This
# zips the same files from the working tree instead: the ones `ext.toml` includes, and this machine's native module.
def build_archive(root: Path, folder: Path) -> Path:
    try:
        project = load_project(root)
    except ProjectError as error:
        raise BlenderSessionError(str(error)) from error

    if project.extension_id is None:
        raise BlenderSessionError(f"{root} is not an extension")

    archive = folder / f"{project.extension_id}.zip"

    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for directory, folders, files in os.walk(project.root):
            folders[:] = sorted(name for name in folders if name not in SKIPPED_FOLDERS)

            for name in sorted(files):
                path = Path(directory) / name
                relative = path.relative_to(project.root).as_posix()

                if is_included(relative, project.include):
                    bundle.write(path, relative)

        for crate in project.crates:
            binary = Path(crate) / host_platform().binary_name

            if not (project.root / binary).is_file():
                raise BlenderSessionError(f"{binary.as_posix()} is missing. Build it with tooling/build_native.py")

            bundle.write(project.root / binary, binary.as_posix())

    return archive


def install(root: Path, blender: str, folder: Path, helpers: Sequence[Path] = ()) -> Session:
    archive = build_archive(root, folder)
    profile = folder / "profile"
    environment = {**os.environ, "BLENDER_USER_RESOURCES": str(profile)}
    command = [blender, "--factory-startup", "--command", "extension", "install-file", "--repo", REPOSITORY]
    completed = subprocess.run(
        [*command, str(archive)], env=environment, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )

    if completed.returncode != 0:
        raise BlenderSessionError(f"Installing {archive.name} failed:\n{completed.stdout}{completed.stderr}")

    return Session(blender, profile, f"bl_ext.{REPOSITORY}.{archive.stem}", tuple(helpers))


# The script runs after the extension is enabled, with `blender_scenes` imported as `scenes`.
# Each call to `scenes.record` adds one result, and the results are returned when Blender exits.
#
# If an extension saves a file to the profile's config folder, such as its preferences,
# the next run loads it. The folder is emptied before each run so that every run starts
# from the defaults. `config_files` are then written to the folder, keyed by file name.
def run(session: Session, script: str, folder: Path, config_files: Mapping[str, str] | None = None) -> Outcome:
    config = session.profile / "config"
    shutil.rmtree(config, ignore_errors=True)

    for name, text in (config_files or {}).items():
        (config / name).parent.mkdir(parents=True, exist_ok=True)
        (config / name).write_text(text, encoding="utf-8")

    results = folder / "results.json"
    results.unlink(missing_ok=True)
    environment = {**os.environ, "BLENDER_USER_RESOURCES": str(session.profile)}
    prelude = f"import sys\nsys.path.insert(0, {str(SCENES.parent)!r})\n"
    epilogue = "\nscenes.finish()\n"
    coverage = os.environ.get(COVERAGE_VARIABLE)

    # Coverage starts before the extension is enabled, so that the code run on import and on registration is counted.
    if coverage:
        data = Path(coverage).parent / "data" / "coverage"
        source = session.profile / "extensions" / REPOSITORY / session.module.rsplit(".", 1)[-1]
        prelude += f"sys.path.insert(0, {coverage!r})\nimport coverage\n"
        options = f"data_file={str(data)!r}, data_suffix=True, source=[{str(source)!r}]"
        prelude += f"_coverage = coverage.Coverage({options})\n"
        prelude += "_coverage.start()\n"
        epilogue += "_coverage.stop()\n_coverage.save()\n"

    prelude += "import blender_scenes as scenes\n"
    prelude += f"scenes.start({session.module!r}, {str(results)!r})\n"

    for helper in session.helpers:
        prelude += f"sys.path.insert(0, {str(helper.parent)!r})\nimport {helper.stem}\n"

    arguments = ["--background", "--factory-startup", "--python-exit-code", "1"]
    arguments += ["--python-expr", prelude + script + epilogue]
    completed = subprocess.run(
        [session.blender, *arguments],
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = completed.stdout + completed.stderr

    if completed.returncode != 0 or not results.is_file():
        raise BlenderSessionError(f"Blender failed:\n{output}")

    recorded = json.loads(results.read_text(encoding="utf-8"))
    errors = recorded.pop("errors")

    return Outcome(recorded, errors, output)


# If there is no snapshot at `path` yet, the result is `None`, so the comparison fails until one is written.
def snapshot(path: Path, value: Any) -> Any:
    if os.environ.get(SNAPSHOT_VARIABLE):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="")

    if not path.is_file():
        return None

    return json.loads(path.read_text(encoding="utf-8"))
