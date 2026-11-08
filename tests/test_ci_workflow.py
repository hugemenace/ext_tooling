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

    return {match.group("name"): section[match.end() : end] for match, end in zip(starts, ends)}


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


def test_the_dispatch_job_runs_no_repository_code() -> None:
    dispatch = jobs(WORKFLOW.read_text("utf-8"))["dispatch"]

    assert "actions/checkout" not in dispatch
    assert "python" not in dispatch
    assert "permissions: {}" in dispatch
