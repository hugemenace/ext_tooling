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
import hashlib
import urllib.error

from pathlib import Path
from typing import NamedTuple

from .downloads import open_url


# Without a token, GitHub allows 60 API requests an hour from each IP address. CI passes
# its workflow token in this variable, so the request counts against the token's own limit.
TOKEN_VARIABLE = "GH_TOKEN"


class ReleaseError(Exception):
    pass


class ReleaseAsset(NamedTuple):
    digest: str
    url: str


def download_url(repository: str, tag: str, file_name: str) -> str:
    return f"https://github.com/{repository}/releases/download/{tag}/{file_name}"


def release_url(repository: str, tag: str) -> str:
    return f"https://api.github.com/repos/{repository}/releases/tags/{tag}"


def release_asset(release: dict[str, object], file_name: str, project: str) -> ReleaseAsset:
    assets = release.get("assets")

    for asset in assets if isinstance(assets, list) else []:
        if not isinstance(asset, dict) or asset.get("name") != file_name:
            continue

        algorithm, _, digest = str(asset.get("digest") or "").partition(":")

        if algorithm != "sha256" or not digest:
            raise ReleaseError(f"GitHub publishes no SHA-256 digest for {file_name}")

        url = asset.get("url")

        if not isinstance(url, str) or not url:
            raise ReleaseError(f"GitHub publishes no API address for {file_name}")

        return ReleaseAsset(digest, url)

    raise ReleaseError(f"{file_name} isn't in {project}'s published release")


# The file is checked against the SHA-256 digest that GitHub publishes for it, so a changed or damaged file is refused.
def download_release_file(repository: str, tag: str, file_name: str, project: str, destination: Path) -> None:
    token = os.environ.get(TOKEN_VARIABLE)

    with open_url(release_url(repository, tag), {"Authorization": f"Bearer {token}"} if token else None) as response:
        asset = release_asset(json.load(response), file_name, project)

    _download(download_url(repository, tag, file_name), asset, destination)

    with destination.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != asset.digest:
            raise ReleaseError(f"{file_name} doesn't match the digest GitHub publishes for it")


# Neither download sends the token. Otherwise, `urllib` would
# send it on to the file storage host that GitHub redirects to.
def _download(url: str, asset: ReleaseAsset, destination: Path) -> None:
    print(f"Downloading {url}", file=sys.stderr, flush=True)

    # If GitHub fails a release's download link, its API can still serve the same file. So
    # the link is tried once, and the API is used with the usual retries if the link fails.
    try:
        response = open_url(url, retry_delays=())
    except urllib.error.URLError as error:
        print(f"Download failed ({error}), downloading {asset.url} instead", file=sys.stderr, flush=True)
        response = open_url(asset.url, {"Accept": "application/octet-stream"})

    with response, destination.open("wb") as file:
        shutil.copyfileobj(response, file)
