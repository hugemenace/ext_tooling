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

from lib.project import TOOLING_DIRECTORY


WORKFLOW = TOOLING_DIRECTORY / ".github" / "workflows" / "ci.yml"
TEMPLATE = TOOLING_DIRECTORY / "templates" / "ci.yml.template"
SECRET = re.compile(r"secrets\.(?P<name>[A-Z_]+)")
JOB = re.compile(r"^  (?P<name>[a-z-]+):\n", re.MULTILINE)


def jobs(workflow: str) -> dict[str, str]:
    section = workflow.split("\njobs:\n", 1)[1]
    starts = list(JOB.finditer(section))
    ends = [match.start() for match in starts[1:]] + [len(section)]

    return {match.group("name"): section[match.end() : end] for match, end in zip(starts, ends, strict=True)}


def declared_secrets(workflow: str) -> set[str]:
    triggers = workflow.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    block = triggers.split("    secrets:\n", 1)[1]

    return set(re.findall(r"^      (?P<name>[A-Z_]+):$", block, re.MULTILINE))


def test_the_shared_workflow_declares_every_secret_it_reads() -> None:
    workflow = WORKFLOW.read_text("utf-8")

    assert {match.group("name") for match in SECRET.finditer(workflow)} == declared_secrets(workflow)


def test_the_caller_passes_only_the_declared_secrets() -> None:
    template = TEMPLATE.read_text("utf-8")

    assert "inherit" not in template
    assert {match.group("name") for match in SECRET.finditer(template)} == declared_secrets(WORKFLOW.read_text("utf-8"))


def test_only_the_dispatch_job_can_write_to_other_repositories() -> None:
    writers = {name for name, body in jobs(WORKFLOW.read_text("utf-8")).items() if "permission-contents: write" in body}
    dispatchers = {name for name, body in jobs(WORKFLOW.read_text("utf-8")).items() if "/dispatches" in body}

    assert writers == dispatchers == {"dispatch"}


# Every job but the dispatch job runs code from the repository or its packages, and any process in a job can read the
# job's secrets from memory. So the key of the app that can write to other repositories is only used by that job.
def test_only_the_dispatch_job_uses_the_app_that_can_write() -> None:
    workflow = WORKFLOW.read_text("utf-8")
    users = {name for name, body in jobs(workflow).items() if "HM_APP_" in body}
    header = workflow.split("\njobs:\n", 1)[0].split("\nenv:\n", 1)[1]

    assert users == {"dispatch"}
    assert "HM_APP_" not in header


# GitHub counts a skipped job as a passed required check, so the
# check job must run and fail when a build fails, never be skipped.
def test_the_check_job_fails_rather_than_skips_when_a_build_fails_or_is_canceled() -> None:
    verify = jobs(WORKFLOW.read_text("utf-8"))["verify"]

    assert "needs.build.result" not in verify.split("steps:", 1)[0]
    assert "needs.build.result == 'failure' || needs.build.result == 'cancelled'" in verify


# The plan job defines the token step, and the build and verify jobs repeat it by its anchor.
def test_the_checkouts_use_only_the_read_only_app() -> None:
    workflow_jobs = jobs(WORKFLOW.read_text("utf-8"))
    token_step = workflow_jobs["plan"].split("- &app-token\n", 1)[1].split("\n\n", 1)[0]

    assert "secrets.HM_READ_APP_PRIVATE_KEY" in token_step
    assert all("- *app-token\n" in workflow_jobs[name] for name in ("build", "verify"))


def test_the_dispatch_job_runs_no_repository_code() -> None:
    dispatch = jobs(WORKFLOW.read_text("utf-8"))["dispatch"]

    assert "actions/checkout" not in dispatch
    assert "python" not in dispatch
    assert "permissions: {}" in dispatch


# The checks install packages and run the crates' build scripts, so the token that can
# publish a release is only held by a job that checks out nothing and runs no code.
def test_only_the_publish_job_can_write_to_this_repository() -> None:
    workflow_jobs = jobs(WORKFLOW.read_text("utf-8"))
    writers = {name for name, body in workflow_jobs.items() if re.search(r"(?m)^ +contents: write$", body)}
    publish = workflow_jobs["publish"]

    assert writers == {"publish"}
    assert "actions/checkout" not in publish
    assert "python" not in publish
    assert "needs: [plan, publish]" in workflow_jobs["dispatch"]


def test_each_native_module_is_loaded_on_the_runner_that_built_it() -> None:
    build = jobs(WORKFLOW.read_text("utf-8"))["build"]

    assert "if: matrix.load == 'true'" in build
    assert 'build_native.py" --load' in build


# Every repository pins a tooling release that has each script and option the workflow
# calls, so the workflow calls them directly instead of checking for them first.
def test_the_workflow_does_not_check_which_tooling_release_it_runs_with() -> None:
    workflow = WORKFLOW.read_text("utf-8")

    assert "predates" not in workflow
    assert "grep --quiet --" not in workflow
    assert '[ -f "$tooling/install_slangc.py" ]' not in workflow


def test_every_job_has_a_timeout() -> None:
    for name, body in jobs(WORKFLOW.read_text("utf-8")).items():
        assert "timeout-minutes:" in body, name


def test_only_a_pull_request_cancels_its_older_run() -> None:
    template = TEMPLATE.read_text("utf-8")
    group = "github.event_name == 'pull_request' && format('ci-{0}', github.ref) || github.run_id"

    assert f"group: ${{{{ {group} }}}}" in template
    assert "cancel-in-progress: true" in template


def test_a_repository_with_a_crate_installs_the_cargo_tools_before_the_checks() -> None:
    verify = jobs(WORKFLOW.read_text("utf-8"))["verify"]
    install = verify.index('install_cargo_tools.py" --into')

    assert install < verify.index('check.py"')
    assert "if: hashFiles('rust-toolchain.toml') != ''" in verify[verify.rindex("- name:", 0, install) : install]


def test_the_builds_and_the_checks_install_slangc_before_they_compile_the_shaders() -> None:
    workflow = jobs(WORKFLOW.read_text("utf-8"))

    assert workflow["build"].index('install_slangc.py" --into') < workflow["build"].index('build_native.py"')
    assert workflow["verify"].index("- *slangc") < workflow["verify"].index('check.py"')
