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


import pytest

from typing import Any
from lib.versions import Version
from lib.releases import Asset, Release, github_token, parse_releases


def release_data(
    tag: str, draft: bool = False, prerelease: bool = False, assets: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "assets": [{"name": name, "url": f"https://api.github.com/assets/{name}"} for name in assets],
    }


def test_only_stable_releases_are_read_with_every_asset() -> None:
    data = [
        release_data("v1.1.0", assets=("demo-1.1.0.zip", "allowlist.json")),
        release_data("v1.2.0", draft=True),
        release_data("v1.2.0-rev1", prerelease=True),
        release_data("v1.1.0-rev2"),
        release_data("nightly"),
    ]

    assert parse_releases(data) == [
        Release(
            "v1.1.0",
            (
                Asset("demo-1.1.0.zip", "https://api.github.com/assets/demo-1.1.0.zip"),
                Asset("allowlist.json", "https://api.github.com/assets/allowlist.json"),
            ),
        ),
    ]


def test_prereleases_are_read_only_when_asked_for() -> None:
    data = [
        release_data("v1.1.0"),
        release_data("v1.2.0-rev1", prerelease=True),
        release_data("v1.2.0-rev2", draft=True, prerelease=True),
        release_data("v1.2.0", prerelease=True),
        release_data("nightly", prerelease=True),
    ]

    assert [release.tag for release in parse_releases(data)] == ["v1.1.0"]
    assert [release.tag for release in parse_releases(data, prereleases=True)] == ["v1.1.0", "v1.2.0-rev1"]


def test_a_release_carries_its_tag_as_a_version() -> None:
    assert Release("v1.10.0", ()).version == Version(1, 10, 0)
    assert Release("v1.11.0-rev4", ()).version == Version(1, 11, 0)


def test_the_token_comes_from_the_environment_before_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "from-environment")

    assert github_token() == "from-environment"

    monkeypatch.delenv("GITHUB_TOKEN")
    monkeypatch.setenv("PATH", "")

    assert github_token() is None
