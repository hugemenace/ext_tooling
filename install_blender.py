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
import time
import shutil
import hashlib
import tarfile
import argparse
import tempfile
import urllib.error
import urllib.request

from pathlib import Path
from http import HTTPStatus
from lib.versions import Version
from http.client import HTTPResponse
from lib.native import host_platform
from lib.blender import LATEST, DIGESTS, MINIMUM
from concurrent.futures import ThreadPoolExecutor
from lib.project import ProjectError, load_project
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR


RELEASES = "https://download.blender.org/release"
PLATFORM = "linux-x64"

# download.blender.org refuses Python's default user agent.
USER_AGENT = "hugemenace-ext-tooling"

# download.blender.org is behind Cloudflare, which sometimes refuses a request from a CI runner's
# address. A refused or failed request is tried again after each of these pauses, in seconds.
RETRY_DELAYS = (5, 15, 45)

RETRY_STATUSES = frozenset({
    HTTPStatus.FORBIDDEN,
    HTTPStatus.TOO_MANY_REQUESTS,
    HTTPStatus.INTERNAL_SERVER_ERROR,
    HTTPStatus.BAD_GATEWAY,
    HTTPStatus.SERVICE_UNAVAILABLE,
    HTTPStatus.GATEWAY_TIMEOUT,
})
VARIABLES = {"BLENDER_MIN": MINIMUM, "BLENDER_LATEST": LATEST}


class InstallError(Exception):
    pass


def build_name(version: Version) -> str:
    return f"blender-{version}-{PLATFORM}"


def archive_url(version: Version) -> str:
    return f"{RELEASES}/Blender{version.major}.{version.minor}/{build_name(version)}.tar.xz"


def checksums_url(version: Version) -> str:
    return f"{RELEASES}/Blender{version.major}.{version.minor}/blender-{version}.sha256"


def expected_digest(checksums: str, file_name: str) -> str:
    for line in checksums.splitlines():
        digest, _, name = line.partition(" ")

        if name.strip() == file_name:
            return digest

    raise InstallError(f"{file_name} isn't in Blender's published checksums")


def published_digest(version: Version) -> str:
    with open_url(checksums_url(version)) as response:
        return expected_digest(response.read().decode("utf-8"), f"{build_name(version)}.tar.xz")


def install(version: Version, digest: str, directory: Path, archives: Path | None) -> Path:
    binary = directory / build_name(version) / "blender"

    if binary.is_file():
        return binary

    with tempfile.TemporaryDirectory() as temporary:
        archive = (archives or Path(temporary)) / f"{build_name(version)}.tar.xz"

        if not archive.is_file() or _file_digest(archive) != digest:
            _download(version, digest, archive)

        with tarfile.open(archive) as tar:
            tar.extractall(directory, filter="data")

    if not binary.is_file():
        raise InstallError(f"{archive.name} has no blender executable at the expected path")

    return binary


def _download(version: Version, digest: str, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)

    # The download is written to another file and only renamed to the archive's name
    # once it matches the digest, so a partial or wrong download is never kept.
    partial = archive.with_name(f"{archive.name}.part")
    print(f"Downloading {archive_url(version)}", file=sys.stderr, flush=True)

    try:
        with open_url(archive_url(version)) as response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)

        if _file_digest(partial) != digest:
            raise InstallError(f"{archive.name} doesn't match its pinned digest")

        partial.replace(archive)
    finally:
        partial.unlink(missing_ok=True)


def _file_digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def open_url(url: str) -> HTTPResponse:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    for delay in RETRY_DELAYS:
        try:
            return urllib.request.urlopen(request)
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUSES:
                raise

            reason = str(error)
        except urllib.error.URLError as error:
            reason = str(error)

        print(f"install_blender: {url} failed ({reason}), trying again in {delay}s", file=sys.stderr, flush=True)
        time.sleep(delay)

    return urllib.request.urlopen(request)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install the Linux builds of the minimum and latest Blender, and print their variables.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", help="The folder to install into. Builds already there are reused.")
    action.add_argument("--needed", action="store_true", help="Print whether this repository's checks need Blender.")
    action.add_argument(
        "--digests",
        action="store_true",
        help="Print the digests Blender publishes for the two versions' Linux builds, to pin in lib/blender.py.",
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
                print(f"{version}: {published_digest(version)}")
        except (InstallError, OSError) as error:
            print(f"install_blender: {error}", file=sys.stderr)

            return FAILURE

        return SUCCESS

    try:
        supported = host_platform().name == PLATFORM
    except ProjectError:
        supported = False

    if not supported:
        print(f"install_blender: only {PLATFORM} builds install this way; get others from blender.org", file=sys.stderr)

        return USAGE_ERROR

    directory = Path(arguments.into).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    versions = list(VARIABLES.values())
    archives = Path(arguments.archives).resolve() if arguments.archives else None

    try:
        with ThreadPoolExecutor() as executor:
            binaries = list(
                executor.map(
                    install,
                    versions,
                    [DIGESTS[version] for version in versions],
                    [directory] * len(versions),
                    [archives] * len(versions),
                ),
            )
    except (InstallError, OSError, tarfile.TarError) as error:
        print(f"install_blender: {error}", file=sys.stderr)

        return FAILURE

    for name, binary in zip(VARIABLES, binaries):
        print(f"{name}={binary}")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
