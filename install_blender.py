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
import shutil
import hashlib
import tarfile
import zipfile
import argparse
import tempfile
import subprocess
import http.client

from pathlib import Path
from lib.versions import Version
from lib.archives import extract_archive
from lib.blender import LATEST, DIGESTS, MINIMUM
from lib.downloads import RETRY_DELAYS, open_url
from concurrent.futures import ThreadPoolExecutor
from lib.project import ProjectError, load_project
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.native import PLATFORMS, Platform, host_platform


RELEASES = "https://download.blender.org/release"

# Huge Menace's copy of the archives comes first, then download.blender.org, then mirrors of it with the
# same layout. Every archive is checked against its pinned digest, so any of these sources can serve it.
SOURCES = (
    "https://download.hugemenace.co/blender/release",
    RELEASES,
    "https://mirrors.ocf.berkeley.edu/blender/release",
    "https://mirror.clarkson.edu/blender/release",
    "https://ftp.nluug.nl/pub/graphics/blender/release",
    "https://ftp.halifax.rwth-aachen.de/blender/release",
)

ARCHIVE_SUFFIXES = {"linux": ".tar.xz", "macos": ".dmg", "windows": ".zip"}

# Each path is relative to the build's folder.
EXECUTABLES = {"linux": "blender", "macos": "Blender.app/Contents/MacOS/Blender", "windows": "blender.exe"}

APP = "Blender.app"

VARIABLES = {"BLENDER_MIN": MINIMUM, "BLENDER_LATEST": LATEST}


class InstallError(Exception):
    pass


def build_name(version: Version, target: Platform) -> str:
    return f"blender-{version}-{target.name}"


def archive_name(version: Version, target: Platform) -> str:
    return f"{build_name(version, target)}{ARCHIVE_SUFFIXES[target.system]}"


def archive_urls(version: Version, target: Platform) -> list[str]:
    folder = f"Blender{version.major}.{version.minor}"

    return [f"{source}/{folder}/{archive_name(version, target)}" for source in SOURCES]


def checksums_url(version: Version) -> str:
    return f"{RELEASES}/Blender{version.major}.{version.minor}/blender-{version}.sha256"


def expected_digest(checksums: str, file_name: str) -> str:
    for line in checksums.splitlines():
        digest, _, name = line.partition(" ")

        if name.strip() == file_name:
            return digest

    raise InstallError(f"{file_name} isn't in Blender's published checksums")


def pinned_digest(version: Version, target: Platform) -> str:
    digest = DIGESTS[version].get(target.name)

    if digest is None:
        raise InstallError(f"Blender {version} has no {target.name} build")

    return digest


# If Blender publishes no build for a platform, that platform is left out.
def published_digests(version: Version) -> dict[str, str]:
    with open_url(checksums_url(version)) as response:
        checksums = response.read().decode("utf-8")

    digests: dict[str, str] = {}

    for target in PLATFORMS.values():
        try:
            digests[target.name] = expected_digest(checksums, archive_name(version, target))
        except InstallError:
            continue

    return digests


# The Linux and Windows archives each contain the build's folder. The macOS disk
# image contains only `Blender.app`, so the app is copied into a new build folder.
def install(version: Version, target: Platform, digest: str, directory: Path, archives: Path | None) -> Path:
    folder = directory / build_name(version, target)
    binary = folder / EXECUTABLES[target.system]

    if binary.is_file():
        return binary

    with tempfile.TemporaryDirectory() as temporary:
        archive = (archives or Path(temporary)) / archive_name(version, target)

        if not archive.is_file() or _file_digest(archive) != digest:
            _download(version, target, digest, archive)

        if target.system == "macos":
            _copy_app(archive, folder)
        else:
            extract_archive(archive, directory)

    if not binary.is_file():
        raise InstallError(f"{archive.name} has no blender executable at the expected path")

    return binary


# `ditto` keeps the app's symbolic links, permissions and code signature.
def _copy_app(image: Path, folder: Path) -> None:
    with tempfile.TemporaryDirectory() as mount:
        attach = ["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", mount, str(image)]
        subprocess.run(attach, check=True, capture_output=True)

        try:
            if not (Path(mount) / APP).is_dir():
                raise InstallError(f"{image.name} has no {APP}")

            folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ditto", str(Path(mount) / APP), str(folder / APP)], check=True, capture_output=True)
        finally:
            subprocess.run(["hdiutil", "detach", mount], check=True, capture_output=True)


def _download(version: Version, target: Platform, digest: str, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    urls = archive_urls(version, target)
    failures: list[str] = []

    # If download.blender.org refuses a CI runner's address, every retry comes from that same
    # address. So each source is tried once, and only the last source is retried after a pause.
    for url in urls:
        print(f"Downloading {url}", file=sys.stderr, flush=True)

        try:
            _download_from(url, digest, archive, RETRY_DELAYS if url == urls[-1] else ())

            return
        except (InstallError, OSError, http.client.HTTPException) as error:
            print(f"{url} failed ({error})", file=sys.stderr, flush=True)
            failures.append(f"{url}: {error}")

    raise InstallError(f"{archive.name} couldn't be downloaded from any source:\n" + "\n".join(failures))


def _download_from(url: str, digest: str, archive: Path, retry_delays: tuple[float, ...]) -> None:
    # The download is written to another file and only renamed to the archive's name
    # once it matches the digest, so a partial or wrong download is never kept.
    partial = archive.with_name(f"{archive.name}.part")

    try:
        with open_url(url, retry_delays=retry_delays) as response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)

        if _file_digest(partial) != digest:
            raise InstallError(f"{archive.name} doesn't match its pinned digest")

        partial.replace(archive)
    finally:
        partial.unlink(missing_ok=True)


def _file_digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install this machine's builds of the minimum and latest Blender, and print their variables.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", help="The folder to install into. Builds already there are reused.")
    action.add_argument("--needed", action="store_true", help="Print whether this repository's checks need Blender.")
    action.add_argument(
        "--digests",
        action="store_true",
        help="Print the digests Blender publishes for every platform's build of both versions, for lib/blender.py.",
    )
    parser.add_argument(
        "--archives",
        help="A folder to keep downloaded archives in. One that still matches its digest is reused.",
    )

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    if arguments.needed:
        try:
            print(str(load_project().needs_blender).lower())
        except ProjectError as error:
            print(f"install_blender: {error}", file=sys.stderr)

            return USAGE_ERROR

        return SUCCESS

    if arguments.digests:
        try:
            for version in VARIABLES.values():
                for name, digest in published_digests(version).items():
                    print(f"{version} {name}: {digest}")
        except (InstallError, OSError) as error:
            print(f"install_blender: {error}", file=sys.stderr)

            return FAILURE

        return SUCCESS

    try:
        target = host_platform()
        versions = list(VARIABLES.values())
        digests = [pinned_digest(version, target) for version in versions]
    except (ProjectError, InstallError) as error:
        print(f"install_blender: {error}", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    archives = Path(arguments.archives).resolve() if arguments.archives else None
    count = len(versions)

    try:
        with ThreadPoolExecutor() as executor:
            binaries = list(
                executor.map(install, versions, [target] * count, digests, [directory] * count, [archives] * count),
            )
    except (InstallError, OSError, tarfile.TarError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"install_blender: {error}", file=sys.stderr)

        return FAILURE

    for name, binary in zip(VARIABLES, binaries, strict=True):
        print(f"{name}={binary}")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
