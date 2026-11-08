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
import stat
import pytest
import datetime
import subprocess
import dataclasses

from pathlib import Path
from sync import write_text
from lib.exit_codes import SUCCESS, FAILURE
from lib.project import TOOLING_DIRECTORY, load_project
from lib.changelog import EMPTY, bump_for, section, with_section
from lib.commits import title_problem, message_problem, parse_subject
from release import ReleaseError, apply, undo, plan_release, release_notes, commit_and_tag, check_preconditions
from lib.versions import (
    Version, VersionError, stamp_cargo, parse_version, stamp_manifest, stamp_metadata, stamp_cargo_lock,
)


TODAY = datetime.date(2026, 11, 2)
CARGO = '[package]\nname = "demo-native"\nversion = "0.1.0"\n\n[lib]\nname = "_native"\n'
LOCK = '[[package]]\nname = "pyo3"\nversion = "0.23.0"\n\n[[package]]\nname = "demo-native"\nversion = "0.1.0"\n'
INIT = 'METADATA: dict[str, Any] = {\n    "version": (0, 1, 0),\n    "rev": None,\n}\n'
MANIFEST = 'schema_version = "1.0.0"\nid = "demo"\nversion = "0.1.0"\nname = "Demo"\ntagline = "A demo"\n'


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True, text=True).stdout


def commit(root: Path, subject: str) -> None:
    git(root, "commit", "--quiet", "--allow-empty", "--message", subject)


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    write_text(tmp_path / "ext.toml", 'year = 2026\ncrates = ["native"]\n')
    write_text(tmp_path / "blender_manifest.toml", MANIFEST)
    write_text(tmp_path / "__init__.py", INIT)
    write_text(tmp_path / "native" / "Cargo.toml", CARGO)
    write_text(tmp_path / "native" / "Cargo.lock", LOCK)
    git(tmp_path, "init", "--quiet", "--initial-branch", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "add", "--all")
    commit(tmp_path, "chore: start the project")

    return tmp_path


@pytest.fixture
def origin(repository: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    bare = tmp_path_factory.mktemp("origin")
    git(bare, "init", "--quiet", "--bare", "--initial-branch", "main")
    git(repository, "remote", "add", "origin", str(bare))
    git(repository, "push", "--quiet", "origin", "main")

    return bare


def test_conventional_subjects_are_parsed() -> None:
    parsed = parse_subject("feat(ui)!: require Blender 4.5")

    assert parsed is not None
    assert (parsed.type, parsed.scope, parsed.breaking, parsed.changelog_line) == (
        "feat", "ui", True, "Require Blender 4.5",
    )
    assert parse_subject("Add a thing") is None
    assert parse_subject("feature: add a thing") is None


def test_commit_messages_are_one_conventional_line() -> None:
    assert message_problem("fix: keep the selection\n\n# Please enter the commit message\n") is None
    assert message_problem("Merge branch 'main'\n\nDetails\n") is None
    assert message_problem("fix: keep the selection\n\nWith a body.\n") is not None
    assert message_problem("Fixed it\n") is not None
    assert message_problem("\n# only comments\n") is not None


# A pull request is squash merged with its title as the commit message, so git's own messages are not allowed as titles.
def test_pull_request_titles_are_conventional_with_no_exceptions() -> None:
    assert title_problem("fix: keep the selection") is None
    assert title_problem("Merge branch 'main'") is not None
    assert title_problem('Revert "fix: keep the selection"') is not None
    assert title_problem("fixup! fix: keep the selection") is not None
    assert title_problem("# fix: keep the selection") is not None
    assert title_problem("Fixed it") is not None


def test_commit_msg_checks_a_title_with_the_title_flag(tmp_path: Path) -> None:
    title = tmp_path / "title"
    title.write_text("Merge my changes\n", encoding="utf-8")
    script = [sys.executable, str(TOOLING_DIRECTORY / "commit_msg.py")]

    assert subprocess.run([*script, str(title)], capture_output=True).returncode == SUCCESS
    assert subprocess.run([*script, "--title", str(title)], capture_output=True).returncode == FAILURE


def test_versions_bump_and_parse() -> None:
    version = parse_version("v1.2.3")

    assert (str(version.bumped("major")), str(version.bumped("minor")), str(version.bumped("patch"))) == (
        "2.0.0", "1.3.0", "1.2.4",
    )

    with pytest.raises(VersionError):
        parse_version("1.2")


def test_files_are_stamped() -> None:
    version = Version(1, 2, 3)

    assert 'version = "1.2.3"' in stamp_manifest(MANIFEST, version)
    assert 'schema_version = "1.0.0"' in stamp_manifest(MANIFEST, version)
    assert '"version": (1, 2, 3),' in stamp_metadata(INIT, version)
    assert stamp_cargo(CARGO, version) == CARGO.replace('version = "0.1.0"', 'version = "1.2.3"')
    assert 'name = "pyo3"\nversion = "0.23.0"' in stamp_cargo_lock(LOCK, "demo-native", version)
    assert 'name = "demo-native"\nversion = "1.2.3"' in stamp_cargo_lock(LOCK, "demo-native", version)


def test_changelog_sections_follow_the_commit_types() -> None:
    subjects = ["feat: add the remesh stack", "fix: keep shared data", "chore: tidy", "feat!: require Blender 4.5"]
    commits = [commit for commit in map(parse_subject, subjects) if commit is not None]
    expected = (
        "## 2.0.0 — 2026-11-02\n"
        "\n### Breaking Changes\n\n- Require Blender 4.5\n"
        "\n### Features\n\n- Add the remesh stack\n"
        "\n### Bug Fixes\n\n- Keep shared data\n"
    )

    assert section(Version(2, 0, 0), TODAY, commits) == expected
    assert bump_for(commits) == "major"


def test_release_without_user_facing_changes_says_so() -> None:
    commits = [commit for commit in [parse_subject("chore: tidy")] if commit is not None]

    assert section(Version(1, 0, 1), TODAY, commits).endswith(f"\n\n{EMPTY}\n")
    assert bump_for(commits) == "patch"


def test_new_sections_go_above_older_ones() -> None:
    older = "# Changelog\n\n## 1.0.0 — 2026-01-01\n\nMaintenance release.\n"

    assert with_section(older, "## 1.0.1 — 2026-02-01\n") == (
        "# Changelog\n\n## 1.0.1 — 2026-02-01\n\n## 1.0.0 — 2026-01-01\n\nMaintenance release.\n"
    )
    assert with_section("", "## 1.0.0 — 2026-01-01\n") == "# Changelog\n\n## 1.0.0 — 2026-01-01\n"


def test_release_stamps_commits_and_tags(repository: Path) -> None:
    commit(repository, "feat: add the remesh stack")
    commit(repository, "fix: keep shared data")
    commit(repository, "Something unconventional")
    project = load_project(repository)
    plan = plan_release(project, None, TODAY)

    assert str(plan.version) == "0.2.0"
    assert plan.unconventional == ("Something unconventional",)

    apply(plan)
    commit_and_tag(project, plan, push=False)

    assert git(repository, "log", "-1", "--format=%s").strip() == "chore(release): 0.2.0"
    assert git(repository, "tag", "--list").split() == ["v0.2.0"]
    assert 'version = "0.2.0"' in (repository / "blender_manifest.toml").read_text()
    assert '"version": (0, 2, 0)' in (repository / "__init__.py").read_text()
    assert 'name = "demo-native"\nversion = "0.2.0"' in (repository / "native" / "Cargo.lock").read_text()
    assert "### Features\n\n- Add the remesh stack" in (repository / "CHANGELOG.md").read_text()
    assert git(repository, "status", "--porcelain") == ""


def test_a_theme_release_stamps_its_manifest(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", "year = 2026\n")
    write_text(tmp_path / "blender_manifest.toml", MANIFEST + 'type = "theme"\n')
    git(tmp_path, "init", "--quiet", "--initial-branch", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "add", "--all")
    commit(tmp_path, "feat: add the theme")
    project = load_project(tmp_path)
    plan = plan_release(project, None, TODAY)

    apply(plan)
    commit_and_tag(project, plan, push=False)

    assert 'version = "0.2.0"' in (tmp_path / "blender_manifest.toml").read_text()
    assert not (tmp_path / "__init__.py").exists()
    assert git(tmp_path, "status", "--porcelain") == ""


def test_a_tooling_release_moves_the_major_tag(repository: Path) -> None:
    git(repository, "tag", "v0")
    commit(repository, "feat: add the remesh stack")
    project = dataclasses.replace(load_project(repository), tooling=repository)
    plan = plan_release(project, None, TODAY)
    apply(plan)

    assert commit_and_tag(project, plan, push=False) == ["v0.2.0", "v0"]
    assert git(repository, "rev-parse", "v0^{commit}") == git(repository, "rev-parse", "HEAD")


def test_release_notes_are_the_versions_changelog_section(repository: Path) -> None:
    newer = "## 1.1.0 — 2026-02-01\n\n### Features\n\n- Two\n"
    older = "## 1.0.0 — 2026-01-01\n\nMaintenance release.\n"
    write_text(repository / "CHANGELOG.md", f"# Changelog\n\n{newer}\n{older}")
    project = load_project(repository)

    assert release_notes(project, "1.1.0", TODAY) == "### Features\n\n- Two\n"
    assert release_notes(project, "1.0.0", TODAY) == "Maintenance release.\n"


def test_unreleased_notes_preview_the_commits_since_the_last_tag(repository: Path) -> None:
    git(repository, "tag", "v1.0.0")
    commit(repository, "feat: add the remesh stack")

    assert release_notes(load_project(repository), "1.1.0", TODAY) == "### Features\n\n- Add the remesh stack\n"


def test_next_release_starts_from_the_last_tag(repository: Path) -> None:
    git(repository, "tag", "v1.4.0")
    commit(repository, "fix: keep shared data")

    assert str(plan_release(load_project(repository), None, TODAY).version) == "1.4.1"
    assert str(plan_release(load_project(repository), "2.0.0", TODAY).version) == "2.0.0"

    with pytest.raises(ReleaseError, match="isn't newer"):
        plan_release(load_project(repository), "1.4.0", TODAY)


def test_undo_restores_every_file(repository: Path) -> None:
    commit(repository, "fix: keep shared data")
    plan = plan_release(load_project(repository), None, TODAY)
    apply(plan)
    undo(plan)

    assert git(repository, "status", "--porcelain") == ""
    assert not (repository / "CHANGELOG.md").exists()


def test_prerelease_tags_are_ignored(repository: Path) -> None:
    commit(repository, "feat: do something 1")
    git(repository, "tag", "v1.0.0")
    commit(repository, "feat: do something 2")
    commit(repository, "feat: do something 3")
    git(repository, "tag", "v1.1.0-rev0")
    commit(repository, "feat: do something 4")
    plan = plan_release(load_project(repository), None, TODAY)

    assert (plan.previous_tag, str(plan.version)) == ("v1.0.0", "1.1.0")
    assert "- Do something 2\n- Do something 3\n- Do something 4\n" in plan.section
    assert "Do something 1" not in plan.section


def test_preconditions_refuse_uncommitted_changes(repository: Path) -> None:
    commit(repository, "fix: keep shared data")
    plan = plan_release(load_project(repository), None, TODAY)
    write_text(repository / "__init__.py", INIT + "\n")

    with pytest.raises(ReleaseError, match="uncommitted changes"):
        check_preconditions(load_project(repository), plan, skip_checks=True, push=False)


def test_an_existing_tag_stops_the_release_before_the_checks(repository: Path) -> None:
    commit(repository, "feat: add the remesh stack")
    git(repository, "tag", "v0.2.0")
    git(repository, "reset", "--quiet", "--hard", "HEAD~1")
    commit(repository, "feat: add the bevel stack")
    project = load_project(repository)
    plan = plan_release(project, None, TODAY)

    with pytest.raises(ReleaseError, match="v0.2.0 already exists"):
        check_preconditions(project, plan, skip_checks=False, push=False)


def test_a_tag_on_origin_stops_a_pushed_release(repository: Path, origin: Path) -> None:
    commit(repository, "feat: add the remesh stack")
    git(repository, "tag", "v0.2.0")
    git(repository, "push", "--quiet", "origin", "v0.2.0")
    git(repository, "tag", "--delete", "v0.2.0")
    project = load_project(repository)
    plan = plan_release(project, None, TODAY)
    check_preconditions(project, plan, skip_checks=True, push=False)

    with pytest.raises(ReleaseError, match="v0.2.0 already exists on origin"):
        check_preconditions(project, plan, skip_checks=True, push=True)


def test_a_failed_commit_undoes_the_release(repository: Path) -> None:
    commit(repository, "fix: keep shared data")
    hook = repository / ".git" / "hooks" / "commit-msg"
    write_text(hook, "#!/bin/sh\necho 'rejected by hook' >&2\nexit 1\n")
    hook.chmod(stat.S_IRWXU)
    plan = plan_release(load_project(repository), "0.2.0", TODAY)
    apply(plan)

    with pytest.raises(ReleaseError, match="(?s)Couldn't commit.*rejected by hook"):
        commit_and_tag(load_project(repository), plan, push=False)

    assert git(repository, "status", "--porcelain") == ""
    assert git(repository, "tag", "--list") == ""


def test_a_failed_push_keeps_the_release_and_says_how_to_push(repository: Path, origin: Path) -> None:
    commit(repository, "feat: add the remesh stack")
    git(repository, "push", "--quiet", "origin", "main")
    git(repository, "reset", "--quiet", "--hard", "HEAD~1")
    commit(repository, "feat: add the bevel stack")
    project = load_project(repository)
    plan = plan_release(project, None, TODAY)
    apply(plan)

    with pytest.raises(ReleaseError, match="(?s)couldn't push.*git push --atomic origin HEAD v0.2.0$"):
        commit_and_tag(project, plan, push=True)

    assert git(repository, "log", "-1", "--format=%s").strip() == "chore(release): 0.2.0"
    assert git(repository, "tag", "--list").split() == ["v0.2.0"]
