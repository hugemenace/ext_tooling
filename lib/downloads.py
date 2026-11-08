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
import time
import urllib.error
import urllib.request

from http import HTTPStatus
from http.client import HTTPResponse
from collections.abc import Sequence


# download.blender.org refuses Python's default user agent.
USER_AGENT = "hugemenace-ext-tooling"

# download.blender.org is behind Cloudflare, which sometimes refuses a CI runner's address. GitHub sometimes
# returns a gateway timeout. A refused or failed request is tried again after each of these pauses, in seconds.
RETRY_DELAYS = (5, 15, 45)

RETRY_STATUSES = frozenset({
    HTTPStatus.FORBIDDEN,
    HTTPStatus.TOO_MANY_REQUESTS,
    HTTPStatus.INTERNAL_SERVER_ERROR,
    HTTPStatus.BAD_GATEWAY,
    HTTPStatus.SERVICE_UNAVAILABLE,
    HTTPStatus.GATEWAY_TIMEOUT,
})


def open_url(
    url: str,
    headers: dict[str, str] | None = None,
    retry_delays: Sequence[float] = RETRY_DELAYS,
) -> HTTPResponse:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})

    for delay in retry_delays:
        try:
            return urllib.request.urlopen(request)
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUSES:
                raise

            reason = str(error)
        except urllib.error.URLError as error:
            reason = str(error)

        print(f"{url} failed ({reason}), trying again in {delay}s", file=sys.stderr, flush=True)
        time.sleep(delay)

    return urllib.request.urlopen(request)
