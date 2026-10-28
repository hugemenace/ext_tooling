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


import re
import os
import json
import shutil
import subprocess
import urllib.error
import urllib.request

from pathlib import Path
from typing import IO, Any
from dataclasses import dataclass
from http.client import HTTPMessage

from .commits import STABLE_TAG
from .versions import Version, parse_version


API = "https://api.github.com"
USER_AGENT = "hugemenace-ext-tooling"
TOKEN_VARIABLE = "GITHUB_TOKEN"
REDIRECTS = (301, 302, 303, 307, 308)

PRERELEASE_TAG = re.compile(r"^v\d+\.\d+\.\d+-rev\d+$")
PRERELEASE_SUFFIX = re.compile(r"-rev\d+$")

# Each repository publishes a release a few times a year, so the most recent 100 cover every release a build could need.
PER_PAGE = 100


class ReleaseError(Exception):
    pass


@dataclass(frozen=True)
class Asset:
    name: str
    url: str


@dataclass(frozen=True)
class Release:
    tag: str
    assets: tuple[Asset, ...]

    # A prerelease's tag ends in `-revN`, and its version is the stable version it leads up to.
    @property
    def version(self) -> Version:
        return parse_version(PRERELEASE_SUFFIX.sub("", self.tag))


def parse_releases(data: list[dict[str, Any]], prereleases: bool = False) -> list[Release]:
    return [
        Release(release["tag_name"], tuple(Asset(asset["name"], asset["url"]) for asset in release["assets"]))
        for release in data
        if not release["draft"] and _is_wanted(release, prereleases)
    ]


def github_token() -> str | None:
    token = os.environ.get(TOKEN_VARIABLE)

    if token:
        return token

    if shutil.which("gh") is None:
        return None

    result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)

    if result.returncode != 0:
        return None

    return result.stdout.strip() or None


def fetch_releases(repository: str, token: str | None, prereleases: bool = False) -> list[Release]:
    url = f"{API}/repos/{repository}/releases?per_page={PER_PAGE}"

    try:
        with urllib.request.urlopen(_request(url, token, "application/vnd.github+json")) as response:
            data: Any = json.load(response)
    except urllib.error.HTTPError as error:
        raise ReleaseError(f"Couldn't read {repository}'s releases: HTTP {error.code}") from error

    return parse_releases(data, prereleases)


# GitHub redirects an asset download to a signed URL. The signed URL refuses a
# request that also carries the token, so the redirect is followed without the token.
def download(asset: Asset, token: str | None, path: Path) -> None:
    opener = urllib.request.build_opener(_NoRedirect)

    try:
        response = opener.open(_request(asset.url, token, "application/octet-stream"))
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location")

        if error.code not in REDIRECTS or location is None:
            raise ReleaseError(f"Couldn't download {asset.name}: HTTP {error.code}") from error

        response = urllib.request.urlopen(_request(location, None, "application/octet-stream"))

    with response, path.open("wb") as file:
        shutil.copyfileobj(response, file)


def _request(url: str, token: str | None, accept: str) -> urllib.request.Request:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}

    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    return urllib.request.Request(url, headers=headers)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> None:
        return None


def _is_wanted(release: dict[str, Any], prereleases: bool) -> bool:
    if release["prerelease"]:
        return prereleases and bool(PRERELEASE_TAG.match(release["tag_name"]))

    return bool(STABLE_TAG.match(release["tag_name"]))
