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

from pathlib import Path
from lib.project import TOOLING_DIRECTORY, ProjectError, load_project
from sync import (
    RETIRED, WORKFLOWS, RUST_TOOLCHAIN, VSCODE_SETTINGS, Target, render, targets, retired, is_stale, write_text,
    with_release_profile,
)


PROFILE = '[profile.release]\nlto = true\nstrip = "symbols"\n'
SUBMODULES = ("tooling", "common")
MANIFEST = 'id = "demo"\nname = "Demo"\ntagline = "A demo extension"\n'


def make_project(root: Path, config: str = "year = 2026\n", manifest: str | None = MANIFEST) -> Path:
    write_text(root / "ext.toml", config + "")

    if manifest is not None:
        write_text(root / "blender_manifest.toml", manifest)

    return root


def test_profile_is_appended_when_missing() -> None:
    cargo = '[package]\nname = "demo"\n'

    assert with_release_profile(cargo, PROFILE) == '[package]\nname = "demo"\n\n' + PROFILE


def test_profile_is_replaced_and_following_tables_kept() -> None:
    cargo = '[package]\nname = "demo"\n\n[profile.release]\nlto = false\n\n[dependencies]\npyo3 = "0.23"\n'
    expected = '[package]\nname = "demo"\n\n' + PROFILE + '\n[dependencies]\npyo3 = "0.23"\n'

    assert with_release_profile(cargo, PROFILE) == expected


def test_profile_at_end_of_file_is_replaced() -> None:
    cargo = '[package]\nname = "demo"\n\n[profile.release]\nlto = false\nopt-level = 2'

    assert with_release_profile(cargo, PROFILE) == '[package]\nname = "demo"\n\n' + PROFILE


def test_matching_profile_is_unchanged() -> None:
    cargo = '[package]\nname = "demo"\n\n' + PROFILE + '\n[dependencies]\npyo3 = "0.23"\n'

    assert with_release_profile(cargo, PROFILE) == cargo


def test_render_replaces_only_known_keys() -> None:
    assert render('{"extends": "{tooling}/base.json", "x": {}}', {"tooling": "tooling"}) == (
        '{"extends": "tooling/base.json", "x": {}}'
    )


def test_name_and_tagline_come_from_the_manifest(tmp_path: Path) -> None:
    project = load_project(make_project(tmp_path))

    assert (project.name, project.tagline, project.year) == ("Demo", "A demo extension", 2026)


def test_name_in_ext_toml_is_rejected_for_an_extension(tmp_path: Path) -> None:
    make_project(tmp_path, config='name = "Demo"\nyear = 2026\n')

    with pytest.raises(ProjectError, match="comes from blender_manifest.toml"):
        load_project(tmp_path)


def test_project_without_manifest_reads_ext_toml(tmp_path: Path) -> None:
    make_project(tmp_path, config='name = "Common"\ntagline = "Shared code"\nyear = 2025\n', manifest=None)

    assert load_project(tmp_path).name == "Common"


def test_only_extensions_the_tooling_and_opted_in_projects_need_blender(tmp_path: Path) -> None:
    shared = 'name = "Common"\ntagline = "Shared code"\nyear = 2025\n'

    assert load_project(make_project(tmp_path / "extension")).needs_blender
    assert load_project(TOOLING_DIRECTORY).needs_blender
    assert not load_project(make_project(tmp_path / "shared", config=shared, manifest=None)).needs_blender
    assert load_project(
        make_project(tmp_path / "tested", config=shared + "blender_tests = true\n", manifest=None)
    ).needs_blender


def test_blender_tests_must_be_a_boolean(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\nblender_tests = "yes"\n')

    with pytest.raises(ProjectError, match="'blender_tests' must be a bool"):
        load_project(tmp_path)


def test_slangc_is_read_when_pinned(tmp_path: Path) -> None:
    assert load_project(make_project(tmp_path / "plain")).slangc is None
    assert load_project(make_project(tmp_path / "pinned", config='year = 2026\nslangc = "2026.18.2"\n')).slangc == (
        "2026.18.2"
    )


def test_root_is_found_from_a_subdirectory(tmp_path: Path) -> None:
    make_project(tmp_path)
    nested = tmp_path / "modules" / "core"
    nested.mkdir(parents=True)

    assert load_project(nested).root == tmp_path.resolve()


def test_crate_without_cargo_toml_is_an_error(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\ncrates = ["native"]\n')

    with pytest.raises(ProjectError, match="has no Cargo.toml"):
        targets(load_project(tmp_path))


def test_the_rust_toolchain_is_pinned_at_the_root_only_with_crates(tmp_path: Path) -> None:
    without_crates = make_project(tmp_path / "plain")
    with_crates = make_project(tmp_path / "native", config='year = 2026\ncrates = ["native"]\n')
    write_text(with_crates / "native" / "Cargo.toml", '[package]\nname = "native"\n')

    def toolchains(root: Path) -> list[Path]:
        return [target.path for target in targets(load_project(root)) if target.path.name == RUST_TOOLCHAIN]

    assert toolchains(without_crates) == []
    assert toolchains(with_crates) == [with_crates / RUST_TOOLCHAIN]


def test_rust_analyzer_is_linked_to_each_crate_only_with_crates(tmp_path: Path) -> None:
    without_crates = make_project(tmp_path / "plain")
    with_crates = make_project(tmp_path / "native", config='year = 2026\ncrates = ["modules/native", "other"]\n')
    write_text(with_crates / "modules" / "native" / "Cargo.toml", '[package]\nname = "native"\n')
    write_text(with_crates / "other" / "Cargo.toml", '[package]\nname = "other"\n')

    def settings(root: Path) -> str:
        return next(target.content for target in targets(load_project(root)) if target.path == root / VSCODE_SETTINGS)

    linked = '"rust-analyzer.linkedProjects": ["modules/native/Cargo.toml", "other/Cargo.toml"]\n}\n'

    assert settings(without_crates) == (TOOLING_DIRECTORY / "configs" / VSCODE_SETTINGS).read_text(encoding="utf-8")
    assert settings(with_crates).endswith(linked)


# Cargo only reads the release profile of the crate it builds, so a library crate's Cargo.toml is left as it is.
def test_a_library_crate_gets_the_rust_configs_and_toolchain_but_no_profile(tmp_path: Path) -> None:
    root = make_project(
        tmp_path, config='name = "C"\ntagline = "C"\nyear = 2026\nlibrary_crates = ["crate"]\n', manifest=None,
    )
    write_text(root / "crate" / "Cargo.toml", '[package]\nname = "crate"\n')
    written = {target.path: target.content for target in targets(load_project(root))}

    assert root / "crate" / "rustfmt.toml" in written
    assert root / "crate" / "clippy.toml" in written
    assert root / RUST_TOOLCHAIN in written
    assert root / "crate" / "Cargo.toml" not in written
    assert written[root / VSCODE_SETTINGS].endswith('"rust-analyzer.linkedProjects": ["crate/Cargo.toml"]\n}\n')


def test_a_test_crate_gets_the_release_profile(tmp_path: Path) -> None:
    root = make_project(
        tmp_path, config='name = "C"\ntagline = "C"\nyear = 2026\ntest_crates = ["module"]\n', manifest=None,
    )
    write_text(root / "module" / "Cargo.toml", '[package]\nname = "module"\n')
    written = {target.path: target.content for target in targets(load_project(root))}

    assert "[profile.release]" in written[root / "module" / "Cargo.toml"]
    assert root / RUST_TOOLCHAIN in written


def test_license_is_rendered_from_the_project(tmp_path: Path) -> None:
    project = load_project(make_project(tmp_path))
    license_target = next(target for target in targets(project) if target.path.name == "LICENSE")

    assert license_target.content.startswith("Demo: A demo extension\nCopyright (C) 2026 ")


def test_a_proprietary_project_gets_its_own_license_and_no_gpl_text(tmp_path: Path) -> None:
    open_source = make_project(tmp_path / "open")
    proprietary = make_project(tmp_path / "closed", config="year = 2026\nproprietary = true\n")

    def licensing(root: Path) -> dict[str, str]:
        return {
            target.path.name: target.content
            for target in targets(load_project(root))
            if target.path.name in ("LICENSE", "gpl-3.0.txt")
        }

    assert set(licensing(open_source)) == {"LICENSE", "gpl-3.0.txt"}
    assert "GNU General Public License" in licensing(open_source)["LICENSE"]
    assert set(licensing(proprietary)) == {"LICENSE"}
    assert licensing(proprietary)["LICENSE"].startswith("Demo: A demo extension\nCopyright (C) 2026 ")
    assert "All rights reserved." in licensing(proprietary)["LICENSE"]


def test_only_an_open_source_project_gets_the_community_files(tmp_path: Path) -> None:
    open_source = make_project(tmp_path / "open")
    proprietary = make_project(tmp_path / "closed", config="year = 2026\nproprietary = true\n")

    def github_files(root: Path) -> set[str]:
        github = root / ".github"

        return {
            target.path.relative_to(github).as_posix()
            for target in targets(load_project(root))
            if github in target.path.parents
        }

    community = {"CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"}

    assert community | {"CODEOWNERS", "dependabot.yml"} <= github_files(open_source)
    assert not community & github_files(proprietary)
    assert {"CODEOWNERS", "dependabot.yml"} <= github_files(proprietary)


def test_proprietary_must_be_a_boolean(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\nproprietary = "yes"\n')

    with pytest.raises(ProjectError, match="'proprietary' must be a bool"):
        load_project(tmp_path)


def test_the_workflows_are_synced_everywhere_but_the_tooling(tmp_path: Path) -> None:
    def workflows(root: Path) -> dict[str, str]:
        return {
            target.path.name: target.content
            for target in targets(load_project(root))
            if target.path.parent == root / ".github" / "workflows"
        }

    synced = workflows(make_project(tmp_path))

    assert [tmp_path / workflow for workflow in WORKFLOWS] == [
        tmp_path / ".github" / "workflows" / name for name in synced
    ]
    assert "uses: hugemenace/ext_tooling/.github/workflows/ci.yml@v1" in synced["ci.yml"]
    assert not workflows(TOOLING_DIRECTORY)


def test_retired_files_are_found_only_where_a_repository_still_has_them(tmp_path: Path) -> None:
    root = make_project(tmp_path)

    assert not retired(load_project(root))

    for path in RETIRED:
        write_text(root / path, "name: Old\n")

    assert retired(load_project(root)) == [root / path for path in RETIRED]
    assert not set(RETIRED) & set(WORKFLOWS)
    assert not retired(load_project(TOOLING_DIRECTORY))


def test_seeded_files_are_only_stale_when_missing(tmp_path: Path) -> None:
    path = tmp_path / "ruff.toml"
    target = Target(path, 'extend = "tooling/ruff.base.toml"\n', seeded=True)

    assert is_stale(target)

    write_text(path, 'extend = "tooling/ruff.base.toml"\n\n[lint]\nignore = ["F401"]\n')

    assert not is_stale(target)


def test_synced_files_are_stale_when_different(tmp_path: Path) -> None:
    path = tmp_path / ".editorconfig"
    target = Target(path, "root = true\n")
    write_text(path, "root = true\r\n")

    assert is_stale(target)


def seeded_configs(root: Path) -> dict[str, str]:
    return {target.path.name: target.content for target in targets(load_project(root)) if target.seeded}


def test_seeded_configs_leave_out_every_submodule(tmp_path: Path) -> None:
    gitmodules = "".join(f'[submodule "{path}"]\n\tpath = {path}\n\turl = https://x\n' for path in SUBMODULES)
    write_text(make_project(tmp_path) / ".gitmodules", gitmodules)
    seeded = seeded_configs(tmp_path)

    assert '"**/target", "tooling", "common"]' in seeded["pyrightconfig.json"]
    assert 'extend-exclude = ["tooling", "common"]' in seeded["ruff.toml"]


def test_seeded_configs_leave_out_tooling_without_submodules(tmp_path: Path) -> None:
    seeded = seeded_configs(make_project(tmp_path))

    assert '"**/target", "tooling"]' in seeded["pyrightconfig.json"]
    assert 'extend-exclude = ["tooling"]' in seeded["ruff.toml"]


def test_overridden_files_are_only_stale_when_missing(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\noverride = [".github/ISSUE_TEMPLATE/bug_report.yml"]\n')
    bug_report = tmp_path / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml"
    feature_request = tmp_path / ".github" / "ISSUE_TEMPLATE" / "feature_request.yml"

    def stale() -> list[Path]:
        return [target.path for target in targets(load_project(tmp_path)) if is_stale(target)]

    assert bug_report in stale()

    write_text(bug_report, "name: Site problem\n")
    write_text(feature_request, "name: Changed\n")

    assert bug_report not in stale()
    assert feature_request in stale()


def test_overriding_a_file_sync_does_not_write_is_an_error(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\noverride = [".github/ISSUE_TEMPLATE/bug-report.yml"]\n')

    with pytest.raises(ProjectError, match="does not write: .github/ISSUE_TEMPLATE/bug-report.yml"):
        targets(load_project(tmp_path))


def dependabot(root: Path) -> str:
    return next(target.content for target in targets(load_project(root)) if target.path.name == "dependabot.yml")


def test_dependabot_updates_only_the_actions_without_crates_or_packages(tmp_path: Path) -> None:
    config = dependabot(make_project(tmp_path))

    assert "package-ecosystem: github-actions" in config
    assert "cargo" not in config
    assert "npm" not in config


def test_dependabot_updates_each_crate_in_its_own_folder(tmp_path: Path) -> None:
    make_project(tmp_path, config='year = 2026\ncrates = ["modules/native"]\ntest_crates = ["test_module"]\n')
    write_text(tmp_path / "modules" / "native" / "Cargo.toml", '[package]\nname = "native"\n')
    write_text(tmp_path / "test_module" / "Cargo.toml", '[package]\nname = "test_module"\n')

    assert 'package-ecosystem: cargo\n      directories: ["/modules/native", "/test_module"]' in dependabot(tmp_path)


def test_dependabot_updates_npm_packages_where_there_is_a_package_json(tmp_path: Path) -> None:
    make_project(tmp_path, manifest=None, config='name = "Site"\ntagline = "A site"\nyear = 2026\n')
    write_text(tmp_path / "package.json", "{}\n")

    assert 'package-ecosystem: npm\n      directories: ["/"]' in dependabot(tmp_path)
