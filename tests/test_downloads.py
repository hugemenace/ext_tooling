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


import io
import time
import pytest
import urllib.error
import urllib.request

from lib import downloads
from http import HTTPStatus
from email.message import Message
from collections.abc import Callable


def failing_then(
    failures: list[Exception], requests: list[urllib.request.Request] | None = None,
) -> Callable[..., io.BytesIO]:
    def fake_urlopen(request: urllib.request.Request) -> io.BytesIO:
        if requests is not None:
            requests.append(request)

        if failures:
            raise failures.pop(0)

        return io.BytesIO(b"ok")

    return fake_urlopen


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.invalid", code, "refused", Message(), None)


def test_a_refused_request_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    failures: list[Exception] = [
        http_error(HTTPStatus.FORBIDDEN), urllib.error.URLError("reset"), http_error(HTTPStatus.SERVICE_UNAVAILABLE),
    ]
    monkeypatch.setattr(downloads.urllib.request, "urlopen", failing_then(failures))

    assert downloads.open_url("https://example.invalid").read() == b"ok"
    assert delays == list(downloads.RETRY_DELAYS)


def test_a_request_that_keeps_failing_raises_its_last_error(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    failures: list[Exception] = [http_error(HTTPStatus.FORBIDDEN) for _ in range(len(downloads.RETRY_DELAYS) + 1)]
    monkeypatch.setattr(downloads.urllib.request, "urlopen", failing_then(failures))

    with pytest.raises(urllib.error.HTTPError, match="403"):
        downloads.open_url("https://example.invalid")

    assert failures == []


def test_a_missing_file_is_not_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    monkeypatch.setattr(downloads.urllib.request, "urlopen", failing_then([http_error(HTTPStatus.NOT_FOUND)]))

    with pytest.raises(urllib.error.HTTPError, match="404"):
        downloads.open_url("https://example.invalid")

    assert delays == []


def test_every_request_sends_the_user_agent_and_any_extra_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[urllib.request.Request] = []
    monkeypatch.setattr(downloads.urllib.request, "urlopen", failing_then([], requests))

    downloads.open_url("https://example.invalid", {"Authorization": "Bearer token"})

    assert requests[0].get_header("User-agent") == downloads.USER_AGENT
    assert requests[0].get_header("Authorization") == "Bearer token"


def test_no_retry_delays_means_a_single_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    failures: list[Exception] = [http_error(HTTPStatus.GATEWAY_TIMEOUT)]
    monkeypatch.setattr(downloads.urllib.request, "urlopen", failing_then(failures))

    with pytest.raises(urllib.error.HTTPError, match="504"):
        downloads.open_url("https://example.invalid", retry_delays=())

    assert delays == []
