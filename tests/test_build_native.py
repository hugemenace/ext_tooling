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
import pytest
import zipfile
import build_native

from pathlib import Path
from sync import write_text
from types import SimpleNamespace
from lib.native import host_platform
from build_native import BuildError, extract_binary
from lib.project import ProjectError, load_project, run_pre_build


def wheel(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)

    return path


# A running Blender maps the binary it loaded, so the build must give the destination a new file and leave
# that one as it was. Writing into it would change the code a running Blender is about to call into.
def test_a_rebuilt_binary_is_a_new_file_and_the_old_one_is_left_as_it_was(tmp_path: Path) -> None:
    destination = tmp_path / "_native-linux-x64.so"
    destination.write_bytes(b"old build")

    with destination.open("rb") as loaded:
        old_inode = os.fstat(loaded.fileno()).st_ino

        extract_binary(wheel(tmp_path / "built.whl", {"pkg/_native.abi3.so": b"new build"}), destination)

        assert loaded.read() == b"old build"

    assert destination.read_bytes() == b"new build"
    assert destination.stat().st_ino != old_inode
    assert sorted(path.name for path in tmp_path.iterdir()) == ["_native-linux-x64.so", "built.whl"]


def test_a_first_build_writes_the_binary(tmp_path: Path) -> None:
    destination = tmp_path / "_native-windows-x64.pyd"

    extract_binary(wheel(tmp_path / "built.whl", {"_native.pyd": b"binary"}), destination)

    assert destination.read_bytes() == b"binary"


def test_a_wheel_without_exactly_one_native_module_is_refused(tmp_path: Path) -> None:
    destination = tmp_path / "_native-linux-x64.so"
    empty = wheel(tmp_path / "empty.whl", {"pkg/__init__.py": b""})

    with pytest.raises(BuildError, match="exactly one _native module"):
        extract_binary(empty, destination)

    assert not destination.exists()


def test_the_pre_build_script_runs_from_the_project_root(tmp_path: Path) -> None:
    write_text(
        tmp_path / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\npre_build = "scripts/build.py"\n',
    )
    write_text(tmp_path / "scripts" / "build.py", 'open("built.txt", "w").write("built")\n')

    run_pre_build(load_project(tmp_path))

    assert (tmp_path / "built.txt").read_text() == "built"


def test_a_failing_pre_build_script_is_an_error(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\npre_build = "build.py"\n')
    write_text(tmp_path / "build.py", "raise SystemExit(1)\n")

    with pytest.raises(ProjectError, match="build.py failed"):
        run_pre_build(load_project(tmp_path))


def native_project(root: Path) -> Path:
    write_text(root / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\ncrates = ["native"]\n')
    (root / "native").mkdir()

    return root


def test_loading_prints_each_native_modules_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def loaded(crate: Path) -> SimpleNamespace:
        return SimpleNamespace(version=lambda: "1.2.0")

    monkeypatch.setattr(build_native, "load_binary", loaded)
    project = load_project(native_project(tmp_path))

    assert build_native.load_binaries(project) == [f"Loaded native/{host_platform().binary_name}, version 1.2.0"]


def test_a_binary_that_does_not_load_is_an_error(tmp_path: Path) -> None:
    project = load_project(native_project(tmp_path))
    (tmp_path / "native" / host_platform().binary_name).write_bytes(b"not a binary")

    with pytest.raises(BuildError, match="did not load"):
        build_native.load_binaries(project)
