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
import time
import check
import shutil
import pytest
import zipfile
import threading
import subprocess

from pathlib import Path
from sync import write_text
from lib.versions import Version
from lib.exit_codes import SUCCESS
from collections.abc import Callable
from lib.project import load_project
from lib.changelog import latest_version
from check import check_versions, version_sources
from lib.smoke import smoke_test, theme_smoke_test
from lib.cargo_tools import IGNORED_ADVISORIES, audit_command


MANIFEST = 'schema_version = "1.0.0"\nid = "demo"\nversion = "1.2.0"\nname = "Demo"\ntagline = "A demo"\n'
CARGO = '[package]\nname = "demo-native"\nversion = "1.2.0"\n\n[dependencies]\nserde = { version = "1.0.0" }\n'
LOCK = (
    'version = 4\n\n[[package]]\nname = "demo-native"\nversion = "1.2.0"\n\n'
    '[[package]]\nname = "serde"\nversion = "1.0.0"\n'
)
BLENDER = os.environ.get("BLENDER_MIN")
SMOKE_MANIFEST = (
    'schema_version = "1.0.0"\nid = "demo"\nversion = "1.0.0"\nname = "Demo"\ntagline = "A demo"\n'
    'maintainer = "Huge Menace"\ntype = "add-on"\nblender_version_min = "4.2.0"\n'
    'license = ["SPDX:GPL-3.0-or-later"]\n'
)
PREFERENCES = """
import bpy
import json
from pathlib import Path
from typing import Callable


class DemoPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    flag: bpy.props.BoolProperty()
    count: bpy.props.IntProperty(min=0, max=10)
    ratio: bpy.props.FloatProperty(min=0.0, max=1.0)
    colour: bpy.props.FloatVectorProperty(subtype="COLOR", size=3, min=0.0, max=1.0)
    mode: bpy.props.EnumProperty(items=[("ONE", "One", ""), ("TWO", "Two", "")])
    layers: bpy.props.EnumProperty(items=[("A", "A", ""), ("B", "B", "")], options={"ENUM_FLAG"})
    label: bpy.props.StringProperty()
    internal: bpy.props.BoolProperty(options={"SKIP_SAVE"})


def store():
    return Path(bpy.utils.user_resource("CONFIG", create=True)) / "demo_preferences.json"


def preferences():
    return bpy.context.preferences.addons[__package__].preferences
"""
SAVING = PREFERENCES + """

def register():
    bpy.utils.register_class(DemoPreferences)

    if store().is_file():
        for key, value in json.loads(store().read_text()).items():
            setattr(preferences(), key, set(value) if key == "layers" else value)


def unregister():
    names = ("flag", "count", "ratio", "colour", "mode", "layers", "label")
    values = {name: getattr(preferences(), name) for name in names}
    values = {name: sorted(value) if isinstance(value, set) else value for name, value in values.items()}
    values["colour"] = list(values["colour"])
    store().write_text(json.dumps(values))
    bpy.utils.unregister_class(DemoPreferences)
"""
FORGETFUL = PREFERENCES + """

def register():
    bpy.utils.register_class(DemoPreferences)


def unregister():
    bpy.utils.unregister_class(DemoPreferences)
"""
LEAKING = """
import bpy


class WM_OT_demo_leak(bpy.types.Operator):
    bl_idname = "wm.demo_leak"
    bl_label = "Leak"


def handler(*arguments):
    pass


def register():
    bpy.utils.register_class(WM_OT_demo_leak)
    bpy.types.Scene.demo = bpy.props.IntProperty()
    bpy.app.handlers.load_post.append(handler)


def unregister():
    pass
"""
BROKEN = """
def register():
    raise RuntimeError("register exploded")


def unregister():
    pass
"""
UNRESOLVED = """
from __future__ import annotations

import bpy
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bpy.types import Timer


class WM_OT_demo_unresolved(bpy.types.Operator):
    bl_idname = "wm.demo_unresolved"
    bl_label = "Unresolved"
    timer: Timer | None = None


def register():
    bpy.utils.register_class(WM_OT_demo_unresolved)


def unregister():
    bpy.utils.unregister_class(WM_OT_demo_unresolved)
"""
CHATTY = """
def register():
    pass


def unregister():
    print("unregistered")
"""


def git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    write_text(tmp_path / "ext.toml", 'year = 2026\ncrates = ["native"]\n')
    write_text(tmp_path / "blender_manifest.toml", MANIFEST)
    write_text(tmp_path / "__init__.py", 'METADATA = {\n    "version": (1, 2, 0),\n    "hash": None,\n}\n')
    write_text(tmp_path / "native" / "Cargo.toml", CARGO)
    write_text(tmp_path / "native" / "Cargo.lock", LOCK)
    write_text(tmp_path / "CHANGELOG.md", "# Changelog\n\n## 1.2.0 — 2026-11-02\n\n## 1.1.0 — 2026-10-01\n")
    git(tmp_path, "init", "--quiet")

    return tmp_path


def test_every_stamped_file_is_a_source(project: Path) -> None:
    sources = version_sources(load_project(project))

    assert [name for name, _ in sources] == [
        "blender_manifest.toml", "METADATA in __init__.py", "native/Cargo.toml", "native/Cargo.lock", "CHANGELOG.md",
    ]
    assert {version for _, version in sources} == {Version(1, 2, 0)}
    assert check_versions(load_project(project)).status == "pass"


# Each native module's Cargo.lock records a library crate's version, so the library crate keeps one version for good.
def test_a_library_crate_carries_no_version(project: Path) -> None:
    config = (project / "ext.toml").read_text(encoding="utf-8")
    write_text(project / "ext.toml", config + 'library_crates = ["crate"]\n')
    write_text(project / "crate" / "Cargo.toml", '[package]\nname = "crate"\nversion = "0.1.0"\n')

    assert "crate/Cargo.toml" not in [name for name, _ in version_sources(load_project(project))]
    assert check_versions(load_project(project)).status == "pass"


def test_a_theme_has_no_metadata_to_check(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", "year = 2026\n")
    write_text(tmp_path / "blender_manifest.toml", MANIFEST + 'type = "theme"\n')
    git(tmp_path, "init", "--quiet")

    assert [name for name, _ in version_sources(load_project(tmp_path))] == ["blender_manifest.toml"]


def test_a_lock_entry_for_another_crate_is_ignored(project: Path) -> None:
    write_text(project / "native" / "Cargo.lock", LOCK.replace('"1.0.0"', '"9.9.9"'))

    assert check_versions(load_project(project)).status == "pass"


def test_a_mismatch_lists_every_source(project: Path) -> None:
    write_text(project / "native" / "Cargo.toml", CARGO.replace('version = "1.2.0"', 'version = "1.1.0"'))
    outcome = check_versions(load_project(project))

    assert outcome.status == "fail"
    assert "1.1.0  native/Cargo.toml" in outcome.detail
    assert "1.2.0  blender_manifest.toml" in outcome.detail


def test_the_latest_stable_tag_must_match(project: Path) -> None:
    git(project, "add", "--all")
    git(project, "-c", "user.name=Demo", "-c", "user.email=demo@example.com", "commit", "--quiet", "-m", "chore: x")
    git(project, "tag", "v1.3.0")
    git(project, "tag", "v1.4.0-rev0")
    outcome = check_versions(load_project(project))

    assert outcome.status == "fail"
    assert "1.3.0  the v1.3.0 tag" in outcome.detail
    assert "v1.4.0" not in outcome.detail


def test_changelog_versions_are_read_from_either_heading_style() -> None:
    assert latest_version("# Changelog\n\n## 2.0.0 — 2026-11-02\n") == Version(2, 0, 0)
    assert latest_version("# Changelog\n\n### [0.0.8](https://x/compare/v0.0.7...v0.0.8) (2026-10-14)\n") == Version(
        0, 0, 8
    )
    assert latest_version("# Changelog\n") is None


def build_addon(directory: Path, source: str) -> Path:
    archive = directory / "demo.zip"

    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("blender_manifest.toml", SMOKE_MANIFEST)
        zipped.writestr("__init__.py", source)

    return archive


blender_only = pytest.mark.skipif(BLENDER is None, reason="BLENDER_MIN isn't set")


def build_theme(directory: Path, members: dict[str, str]) -> Path:
    archive = directory / "demo.zip"

    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("blender_manifest.toml", SMOKE_MANIFEST.replace('type = "add-on"', 'type = "theme"'))

        for name, text in members.items():
            zipped.writestr(name, text)

    return archive


@blender_only
def test_smoke_applies_a_theme(tmp_path: Path) -> None:
    assert BLENDER is not None
    theme = '<bpy><Theme><view_3d><ThemeView3D wire="#ff0000"/></view_3d></Theme><ThemeStyle/></bpy>'
    result = theme_smoke_test(BLENDER, build_theme(tmp_path, {"demo.xml": theme}), "demo")

    assert result.problems == ()


@blender_only
def test_smoke_reports_a_theme_blender_cannot_apply(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = theme_smoke_test(BLENDER, build_theme(tmp_path, {"demo.xml": "<bpy><Theme/></bpy>"}), "demo")

    assert len(result.problems) == 1
    assert result.problems[0].startswith("Blender could not apply demo.xml:")


@blender_only
def test_smoke_reports_a_theme_without_an_xml_file(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = theme_smoke_test(BLENDER, build_theme(tmp_path, {"themes/demo.xml": "<bpy/>"}), "demo")

    assert result.problems == ("demo has no theme XML at the top of its zip",)


@blender_only
def test_smoke_round_trips_saved_preferences(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, SAVING), "demo")

    assert result.problems == ()
    assert result.preferences == 7


@blender_only
def test_smoke_reports_preferences_lost_on_restart(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, FORGETFUL), "demo")

    assert len(result.problems) == 7
    assert "preferences.count came back as 0 after a restart, not 1" in result.problems


@blender_only
def test_smoke_reports_registrations_left_behind(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, LEAKING), "demo")

    assert "WM_OT_demo_leak is still registered after disabling" in result.problems
    assert "Scene.demo is still registered after disabling" in result.problems
    assert "bpy.app.handlers.load_post still holds a handler after disabling" in result.problems


@blender_only
def test_smoke_reports_a_failing_register(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, BROKEN), "demo")

    assert len(result.problems) == 1
    assert result.problems[0].startswith("Enabling the extension failed:")
    assert "register exploded" in result.problems[0]


@blender_only
def test_smoke_reports_what_enabling_prints(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, UNRESOLVED), "demo")

    assert len(result.problems) == 1
    assert result.problems[0].startswith("Enabling the extension printed to Blender's output:")
    assert "name 'Timer' is not defined" in result.problems[0]


@blender_only
def test_smoke_reports_what_disabling_prints(tmp_path: Path) -> None:
    assert BLENDER is not None
    result = smoke_test(BLENDER, build_addon(tmp_path, CHATTY), "demo")

    assert result.problems == ("Disabling the extension printed to Blender's output:\nunregistered",)


def test_the_checks_that_use_the_gpu_run_one_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    lock = threading.Lock()
    running: set[str] = set()
    overlaps: list[frozenset[str]] = []
    peak = 0

    def fake(name: str) -> Callable[[object], check.Outcome]:
        def run(project: object) -> check.Outcome:
            nonlocal peak

            with lock:
                running.add(name)
                peak = max(peak, len(running))

                if len(running & check.GPU_CHECKS) > 1:
                    overlaps.append(frozenset(running))

            time.sleep(0.05)

            with lock:
                running.discard(name)

            return check.Outcome("pass", "")

        return run

    monkeypatch.setattr(check, "CHECKS", {name: fake(name) for name in check.CHECKS})
    monkeypatch.setattr(check, "load_project", lambda: None)
    monkeypatch.setattr(sys, "argv", ["check.py"])

    assert check.main() == SUCCESS
    assert overlaps == []
    assert peak > 1


# The released repository has two releases, and the project's copy of it is checked out at the first.
def released_submodule(tmp_path: Path) -> Path:
    released = tmp_path / "released"
    released.mkdir()
    git(released, "init", "--quiet")

    for version in ("1.0.0", "1.1.0"):
        git(
            released, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--allow-empty", "-m",
            version,
        )
        git(released, "tag", f"v{version}")

    root = tmp_path / "project"
    write_text(root / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\n')
    write_text(root / ".gitmodules", '[submodule "tooling"]\n\tpath = tooling\n\turl = ../released\n')
    git(tmp_path, "clone", "--quiet", str(released), str(root / "tooling"))
    git(root / "tooling", "checkout", "--quiet", "v1.0.0")

    return root


def test_a_submodule_behind_its_latest_release_is_a_note(tmp_path: Path) -> None:
    outcome = check.check_submodules(load_project(released_submodule(tmp_path)))

    assert (outcome.status, outcome.detail) == ("note", "tooling v1.0.0 is behind v1.1.0")


def test_a_submodule_on_its_latest_release_passes(tmp_path: Path) -> None:
    root = released_submodule(tmp_path)
    git(root / "tooling", "checkout", "--quiet", "v1.1.0")
    outcome = check.check_submodules(load_project(root))

    assert (outcome.status, outcome.detail) == ("pass", "tooling v1.1.0")


def test_a_submodule_whose_remote_cannot_be_read_is_skipped(tmp_path: Path) -> None:
    root = released_submodule(tmp_path)
    git(root / "tooling", "remote", "set-url", "origin", str(tmp_path / "missing"))

    assert check.check_submodules(load_project(root)).status == "skip"


def test_the_audit_ignores_only_the_listed_advisories() -> None:
    command = audit_command("/tools/cargo-audit")

    assert command[:4] == ["/tools/cargo-audit", "audit", "--file", "Cargo.lock"]
    assert command[4:] == [argument for advisory in IGNORED_ADVISORIES for argument in ("--ignore", advisory)]


def test_the_rust_check_fails_if_cargo_audit_is_not_installed(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def which(name: str) -> None:
        return None

    monkeypatch.setattr(shutil, "which", which)
    outcome = check.check_rust(load_project(project))

    assert outcome.status == "fail"
    assert "cargo-audit 0.22.2 is not on PATH" in outcome.detail


def test_the_rust_check_fails_without_running_cargo_if_the_pre_build_fails(project: Path) -> None:
    write_text(project / "ext.toml", 'year = 2026\ncrates = ["native"]\npre_build = "build.py"\n')
    write_text(project / "build.py", 'import sys\n\nprint("no compiler")\nsys.exit(1)\n')
    outcome = check.check_rust(load_project(project))

    assert outcome.status == "fail"
    assert "no compiler" in outcome.detail
    assert "cargo" not in outcome.detail


def test_the_rust_check_runs_the_pre_build_from_the_project_root(
    project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def which(name: str) -> None:
        return None

    write_text(project / "ext.toml", 'year = 2026\ncrates = ["native"]\npre_build = "scripts/build.py"\n')
    write_text(project / "scripts" / "build.py", 'from pathlib import Path\n\nPath("built").write_text("")\n')
    monkeypatch.setattr(shutil, "which", which)
    check.check_rust(load_project(project))

    assert (project / "built").is_file()
