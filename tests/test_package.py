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


import _json
import pytest
import shutil
import zipfile
import subprocess
import package as package_module

from pathlib import Path
from sync import write_text
from build_native import build_matrix
from lib.versions import Version, VersionError
from lib.project import Project, ProjectError, load_project
from package import Build, PackageError, package, current_build
from lib.packaging import zip_name, is_included, packaged_init, packaged_manifest
from lib.native import PLATFORMS, built_crates, load_binary, binary_member, native_crates, host_platform


LINUX = PLATFORMS["linux-x64"]
WINDOWS = PLATFORMS["windows-x64"]
MANIFEST = 'id = "demo"\nversion = "1.0.0"\nname = "Demo"\ntagline = "A demo"\n\n[permissions]\n'
INIT = 'METADATA = {\n    "version": (1, 0, 0),\n    "hash": None,\n    "rev": None,\n}\n'
BUILD = Build(Version(1, 2, 0), 3, "abc123", (2026, 11, 2, 0, 0, 0))


def git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)


# cargo-about is not run by these tests. Its config and command are tested in `test_notices.py`.
@pytest.fixture(autouse=True)
def notices(monkeypatch: pytest.MonkeyPatch) -> None:
    def written(project: Project, platforms: object) -> bytes | None:
        return b"notices" if native_crates(project) else None

    monkeypatch.setattr(package_module, "third_party_notices", written)


@pytest.fixture
def extension(tmp_path: Path) -> Path:
    include = '["__init__.py", "blender_manifest.toml", "modules/**", "native/__init__.py", "CHANGELOG.md"]'
    write_text(tmp_path / "ext.toml", f'year = 2026\ncrates = ["native"]\ninclude = {include}\n')
    write_text(tmp_path / "blender_manifest.toml", MANIFEST)
    write_text(tmp_path / "__init__.py", INIT)
    write_text(tmp_path / "CHANGELOG.md", "# Changelog\n")
    write_text(tmp_path / "modules" / "core" / "engine.py", "X = 1\n")
    write_text(tmp_path / "modules" / "tooling" / "skip.py", "X = 1\n")
    write_text(tmp_path / "native" / "__init__.py", "\n")
    write_text(tmp_path / "native" / "Cargo.toml", '[package]\nname = "demo"\nversion = "1.0.0"\n')
    write_text(tmp_path / "native" / "src" / "lib.rs", "\n")
    write_text(tmp_path / "tests" / "test_engine.py", "\n")
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "add", "--all")
    (tmp_path / "native" / LINUX.binary_name).write_bytes(b"linux binary")

    return tmp_path


def test_include_patterns_and_exclusions() -> None:
    patterns = ("__init__.py", "modules/**", "*.md")

    assert is_included("modules/core/engine.py", patterns)
    assert is_included("CHANGELOG.md", patterns)
    assert not is_included("tests/test_engine.py", patterns)
    assert not is_included("modules/tooling/skip.py", patterns)
    assert not is_included("modules/core/__pycache__/engine.pyc", patterns)
    assert is_included("common/ui.py", ("common/*.py",))
    assert not is_included("common/tests/test_blender.py", ("common/*.py",))
    assert not is_included("common/tests/addon/__init__.py", ("common/*.py",))


def test_zip_names_follow_blenders_split_platform_format() -> None:
    assert zip_name("select_pro", Version(2, 0, 0), None, LINUX) == "select_pro-2.0.0-linux_x64.zip"
    assert zip_name("select_pro", Version(2, 0, 0), 4, WINDOWS) == "select_pro-2.0.0-rev4-windows_x64.zip"
    assert zip_name("relay", Version(1, 0, 0), None, None) == "relay-1.0.0.zip"


def test_manifest_gets_the_version_and_one_platform() -> None:
    packaged = packaged_manifest(MANIFEST, Version(1, 2, 0), [LINUX])

    assert 'version = "1.2.0"\nplatforms = ["linux-x64"]\n' in packaged
    assert packaged.count("platforms") == 1

    replaced = packaged_manifest(packaged, Version(1, 2, 0), [LINUX, WINDOWS])

    assert 'platforms = ["linux-x64", "windows-x64"]\n' in replaced
    assert replaced.count("platforms") == 1


def test_pure_python_manifest_has_no_platforms() -> None:
    assert "platforms" not in packaged_manifest(MANIFEST, Version(1, 2, 0), [])


def test_metadata_gets_the_version_hash_and_rev() -> None:
    packaged = packaged_init(INIT, Version(1, 2, 0), "abc123", 3)

    assert packaged == 'METADATA = {\n    "version": (1, 2, 0),\n    "hash": "abc123",\n    "rev": 3,\n}\n'


def test_only_a_formal_release_needs_and_sets_the_formal_release_flag() -> None:
    marked = INIT.replace('    "rev": None,\n', '    "rev": None,\n    "formal_release": False,\n')

    assert '"formal_release": True,' in packaged_init(marked, Version(1, 2, 0), "abc123", None, formal_release=True)
    assert '"formal_release": False,' in packaged_init(marked, Version(1, 2, 0), "abc123", None)
    assert "formal_release" not in packaged_init(INIT, Version(1, 2, 0), "abc123", None)

    with pytest.raises(VersionError, match='no "formal_release"'):
        packaged_init(INIT, Version(1, 2, 0), "abc123", None, formal_release=True)


def test_package_writes_only_included_files_and_the_platform_binary(extension: Path) -> None:
    path = package(load_project(extension), [LINUX], BUILD, extension / "dist")

    assert path.name == "demo-1.2.0-rev3-linux_x64.zip"

    with zipfile.ZipFile(path) as archive:
        assert sorted(archive.namelist()) == [
            "CHANGELOG.md", "THIRD_PARTY_LICENSES.txt", "__init__.py", "blender_manifest.toml",
            "modules/core/engine.py", "native/__init__.py", "native/_native-linux-x64.so",
        ]
        assert archive.read("THIRD_PARTY_LICENSES.txt") == b"notices"
        assert 'platforms = ["linux-x64"]' in archive.read("blender_manifest.toml").decode()
        assert archive.getinfo("__init__.py").date_time == (2026, 11, 2, 0, 0, 0)


def test_missing_binary_stops_the_package(extension: Path) -> None:
    with pytest.raises(PackageError, match="_native-windows-x64.pyd is missing"):
        package(load_project(extension), [WINDOWS], BUILD, extension / "dist")


def test_a_repository_with_no_commits_has_no_build(extension: Path) -> None:
    with pytest.raises(PackageError, match="Nothing is committed yet"):
        current_build(load_project(extension), None, None)


def test_submodule_crates_are_found_through_their_ext_toml(extension: Path) -> None:
    write_text(extension / ".gitmodules", '[submodule "predict_pro"]\n\tpath = predict_pro\n\turl = https://x\n')
    config = 'name = "P"\ntagline = "P"\nyear = 2025\ncrates = ["native"]\n'
    write_text(extension / "predict_pro" / "ext.toml", config)

    assert native_crates(load_project(extension)) == [extension / "native", extension / "predict_pro" / "native"]


# A library crate is only built as a dependency of a native module, so it has no binary of its own.
def test_library_crates_are_never_built_on_their_own(extension: Path) -> None:
    write_text(extension / ".gitmodules", '[submodule "common"]\n\tpath = common\n\turl = https://x\n')
    write_text(
        extension / "common" / "ext.toml", 'name = "C"\ntagline = "C"\nyear = 2025\nlibrary_crates = ["crate"]\n',
    )

    assert native_crates(load_project(extension)) == [extension / "native"]


def test_the_build_matrix_gives_each_platform_its_runner(extension: Path) -> None:
    config = (extension / "ext.toml").read_text(encoding="utf-8")
    write_text(extension / "ext.toml", config + 'platforms = ["linux-x64", "macos-x64"]\n')
    project = load_project(extension)

    assert build_matrix(project, None) == [
        {"platform": "linux-x64", "runner": "ubuntu-24.04", "target": "x86_64-unknown-linux-gnu", "load": "true"},
        {"platform": "macos-x64", "runner": "macos-15", "target": "x86_64-apple-darwin", "load": "false"},
    ]
    assert [entry["platform"] for entry in build_matrix(project, "linux-x64")] == ["linux-x64"]
    assert build_matrix(project, "windows-x64") == []

    with pytest.raises(ProjectError, match="Unknown platform"):
        build_matrix(project, "linux-arm64")


# A test crate is only for this repository's tests, which load it on the machine they run on.
def test_a_test_crate_is_built_only_for_this_machine_and_never_from_a_submodule(extension: Path) -> None:
    config = (extension / "ext.toml").read_text(encoding="utf-8")
    write_text(extension / "ext.toml", config + 'test_crates = ["tests/native"]\n')
    write_text(extension / ".gitmodules", '[submodule "common"]\n\tpath = common\n\turl = https://x\n')
    write_text(
        extension / "common" / "ext.toml", 'name = "C"\ntagline = "C"\nyear = 2025\ntest_crates = ["tests/native"]\n',
    )
    project = load_project(extension)

    other = next(platform for platform in PLATFORMS.values() if platform != host_platform())

    assert built_crates(project, host_platform()) == [extension / "native", extension / "tests" / "native"]
    assert built_crates(project, other) == [extension / "native"]
    assert native_crates(project) == [extension / "native"]


def test_a_repository_with_only_test_crates_builds_for_linux(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", 'name = "C"\ntagline = "C"\nyear = 2025\ntest_crates = ["tests/native"]\n')
    project = load_project(tmp_path)

    assert [entry["platform"] for entry in build_matrix(project, None)] == ["linux-x64"]
    assert [entry["platform"] for entry in build_matrix(project, "linux-x64")] == ["linux-x64"]


def test_a_project_without_crates_has_nothing_to_build(extension: Path) -> None:
    write_text(extension / "ext.toml", 'year = 2026\nplatforms = ["linux-x64"]\n')

    assert build_matrix(load_project(extension), None) == []


def test_wheel_member_names_are_recognised() -> None:
    assert binary_member(["uven_native/_native.abi3.so", "uven_native/__init__.py"]) == "uven_native/_native.abi3.so"
    assert binary_member(["demo/_native.cp311-win_amd64.pyd"]) == "demo/_native.cp311-win_amd64.pyd"
    assert binary_member(["demo/__init__.py", "demo/_native.so", "other/_native.so"]) is None


def test_load_binary_loads_this_machines_binary_under_the_native_name(tmp_path: Path) -> None:
    if not _json.__file__.endswith(host_platform().extension):
        pytest.skip("`_json` is not a separate binary in this Python")

    shutil.copy(_json.__file__, tmp_path / host_platform().binary_name)

    # `_json` has no `PyInit__native`, so the error shows the file was loaded under the name `_native`.
    with pytest.raises(ImportError, match="PyInit__native"):
        load_binary(tmp_path)


def test_load_binary_ignores_other_platforms_binaries(tmp_path: Path) -> None:
    other = next(platform for platform in PLATFORMS.values() if platform != host_platform())
    (tmp_path / other.binary_name).write_bytes(b"binary")

    with pytest.raises(ImportError, match="build it with build_native.py"):
        load_binary(tmp_path)


THEME_MANIFEST = 'id = "ink"\nversion = "1.0.0"\nname = "Ink"\ntagline = "A theme"\ntype = "theme"\n'


@pytest.fixture
def theme(tmp_path: Path) -> Path:
    config = (
        'year = 2026\ninclude = ["blender_manifest.toml", "LICENSE"]\npre_build = "build.py"\n\n'
        '[generated]\n"ink.xml" = "dist/ink.xml"\n'
    )
    write_text(tmp_path / "ext.toml", config)
    write_text(tmp_path / "blender_manifest.toml", THEME_MANIFEST)
    write_text(tmp_path / "LICENSE", "GPL\n")
    write_text(
        tmp_path / "build.py",
        'import os\nos.makedirs("dist", exist_ok=True)\nopen("dist/ink.xml", "w").write("<bpy/>")\n',
    )
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "add", "--all")

    return tmp_path


def test_a_theme_is_packaged_with_its_generated_files_and_no_init(theme: Path) -> None:
    path = package(load_project(theme), [], BUILD, theme / "dist")

    with zipfile.ZipFile(path) as archive:
        assert sorted(archive.namelist()) == ["LICENSE", "blender_manifest.toml", "ink.xml"]
        assert archive.read("ink.xml") == b"<bpy/>"
        assert 'version = "1.2.0"' in archive.read("blender_manifest.toml").decode()


def test_a_generated_file_the_pre_build_does_not_write_is_an_error(theme: Path) -> None:
    write_text(theme / "build.py", "\n")

    with pytest.raises(PackageError, match="build.py did not write dist/ink.xml"):
        package(load_project(theme), [], BUILD, theme / "dist")


def test_generated_files_need_a_pre_build(theme: Path) -> None:
    write_text(theme / "ext.toml", 'year = 2026\n\n[generated]\n"ink.xml" = "dist/ink.xml"\n')

    with pytest.raises(ProjectError, match="'generated' needs a 'pre_build' script"):
        load_project(theme)
