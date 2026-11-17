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
import zipfile
import datetime
import argparse
import subprocess

from pathlib import Path
from lib.blender import MINIMUM
from dataclasses import dataclass
from lib.cargo_tools import CargoToolError
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.notices import NOTICES_NAME, NoticesError, third_party_notices
from lib.project import Project, ProjectError, load_project, run_pre_build
from lib.versions import Version, VersionError, parse_version, manifest_version
from lib.packaging import zip_name, is_included, packaged_init, packaged_manifest
from lib.native import Platform, native_crates, platform_named, project_platforms


MANIFEST = "blender_manifest.toml"
INIT = "__init__.py"

# The zip format cannot store a timestamp before 1980, so earlier commit times are clamped to 1980.
ZIP_EPOCH = datetime.datetime(1980, 1, 1, tzinfo=datetime.timezone.utc)

# zlib's highest level gives the smallest zips. The output is still identical for identical input.
COMPRESSION_LEVEL = 9

# The owner can read and write each file, and everyone else can only read it. Unix zip
# tools store these permissions in the upper 16 bits of each entry's external attributes.
FILE_MODE = stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH
UNIX_MODE_SHIFT = 16


class PackageError(Exception):
    pass


@dataclass(frozen=True)
class Build:
    version: Version
    rev: int | None
    commit_hash: str
    date_time: tuple[int, int, int, int, int, int]
    formal_release: bool = False


def package(project: Project, platforms: list[Platform], build: Build, output: Path) -> Path:
    if project.extension_id is None:
        raise PackageError(f"Only an extension can be packaged, and {project.root.name} has no {MANIFEST}")

    files = [path for path in tracked_files(project.root) if is_included(path, project.include)]
    required = [MANIFEST, INIT] if project.is_addon else [MANIFEST]

    if any(name not in files for name in required):
        raise PackageError(f"The include list in ext.toml must cover {' and '.join(required)}")

    contents: dict[str, bytes] = {path: (project.root / path).read_bytes() for path in files}
    contents.update(_binaries(project, platforms))
    contents.update(_notices(project, platforms))
    contents.update(_generated(project))
    manifest = contents[MANIFEST].decode("utf-8")
    contents[MANIFEST] = packaged_manifest(manifest, build.version, platforms).encode("utf-8")

    if project.is_addon:
        init = contents[INIT].decode("utf-8")
        contents[INIT] = packaged_init(
            init, build.version, build.commit_hash, build.rev, build.formal_release,
        ).encode("utf-8")
    target = platforms[0] if len(platforms) == 1 else None
    path = output / zip_name(project.extension_id, build.version, build.rev, target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=COMPRESSION_LEVEL) as archive:
        for name in sorted(contents):
            info = zipfile.ZipInfo(name, build.date_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = FILE_MODE << UNIX_MODE_SHIFT
            archive.writestr(info, contents[name])

    return path


def tracked_files(root: Path) -> list[str]:
    output = _git(root, "ls-files", "--recurse-submodules", "-z")

    return [path for path in output.split("\0") if path and (root / path).is_file()]


def validate(path: Path, blender: str) -> None:
    result = subprocess.run([blender, "--command", "extension", "validate", str(path)], capture_output=True, text=True)

    if result.returncode != 0:
        raise PackageError(f"Blender rejected {path.name}:\n{result.stdout}{result.stderr}")


def current_build(project: Project, version: str | None, rev: int | None, formal_release: bool = False) -> Build:
    head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=project.root, capture_output=True)

    if head.returncode != 0:
        raise PackageError("Nothing is committed yet, and a build takes its date and hash from the last commit")

    timestamp = int(_git(project.root, "log", "-1", "--format=%ct").strip())
    committed = max(datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc), ZIP_EPOCH)
    date_time = (committed.year, committed.month, committed.day, committed.hour, committed.minute, committed.second)
    source_version = parse_version(version) if version else manifest_version(_read(project.root / MANIFEST))

    return Build(source_version, rev, _git(project.root, "rev-parse", "HEAD").strip(), date_time, formal_release)


def _binaries(project: Project, platforms: list[Platform]) -> dict[str, bytes]:
    binaries: dict[str, bytes] = {}

    for crate in native_crates(project):
        for target in platforms:
            binary = crate / target.binary_name

            if not binary.is_file():
                relative = binary.relative_to(project.root).as_posix()

                raise PackageError(f"{relative} is missing; build it with build_native.py or download it from CI")

            binaries[binary.relative_to(project.root).as_posix()] = binary.read_bytes()

    return binaries


def _notices(project: Project, platforms: list[Platform]) -> dict[str, bytes]:
    try:
        notices = third_party_notices(project, platforms)
    except (NoticesError, CargoToolError) as error:
        raise PackageError(str(error)) from error

    return {NOTICES_NAME: notices} if notices is not None else {}


# Generated files are not tracked, so `pre_build` writes them again before each package to avoid a stale copy.
def _generated(project: Project) -> dict[str, bytes]:
    if not project.generated:
        return {}

    run_pre_build(project)
    generated: dict[str, bytes] = {}

    for name, path in project.generated:
        built = project.root / path

        if not built.is_file():
            raise PackageError(f"{project.pre_build} did not write {path}")

        generated[name] = built.read_bytes()

    return generated


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True, text=True).stdout


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the extension's zips into dist/, one per platform.")
    parser.add_argument("--platform", action="append", help="Only this platform. Repeat for several.")
    parser.add_argument("--version", help="A prerelease version to stamp into the zips. Needs --rev.")
    parser.add_argument("--rev", type=int, help="The prerelease number. Needs --version.")
    parser.add_argument(
        "--formal-release",
        action="store_true",
        help="Mark the zips as a formal release, which only CI builds for a stable release. Not for a prerelease.",
    )
    parser.add_argument("--combined", action="store_true", help="Also write one all-platform zip for storefronts.")
    parser.add_argument("--no-validate", action="store_true", help="Skip Blender's validation of each zip.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    if (arguments.version is None) != (arguments.rev is None):
        print("package: a prerelease needs both --version and --rev", file=sys.stderr)

        return USAGE_ERROR

    if arguments.formal_release and arguments.version is not None:
        print("package: a prerelease can't be a formal release", file=sys.stderr)

        return USAGE_ERROR

    blender = os.environ.get("BLENDER_MIN")

    if not arguments.no_validate and not blender:
        message = f"set BLENDER_MIN to Blender {MINIMUM} to validate the zips, or pass --no-validate"
        print(f"package: {message}", file=sys.stderr)

        return USAGE_ERROR

    try:
        project = load_project()
        build = current_build(project, arguments.version, arguments.rev, arguments.formal_release)
        every_platform = project_platforms(project)
        chosen = [platform_named(name) for name in arguments.platform] if arguments.platform else every_platform
        output = project.root / "dist"
        groups: list[tuple[list[Platform], Path]] = [([target], output) for target in chosen] or [([], output)]

        if arguments.combined and len(every_platform) > 1:
            groups.append((every_platform, output / "storefront"))

        for platforms, directory in groups:
            path = package(project, platforms, build, directory)

            if blender and not arguments.no_validate:
                validate(path, blender)

            print(path.relative_to(project.root).as_posix())
    except (ProjectError, PackageError, VersionError) as error:
        print(f"package: {error}", file=sys.stderr)

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
