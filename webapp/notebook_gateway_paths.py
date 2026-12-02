#!/usr/bin/env python3
"""Derive notebook gateway paths from container env ``DCS_OPENSANDBOX_URL``.

StereNote task Pods inject the current OpenSandbox / notebook gateway URL into
``DCS_OPENSANDBOX_URL``. Web apps must read this at **runtime** — never hardcode
``task-…`` segments in ``app.py``.

CLI (stdout is a single value, no newline noise):

  python3 notebook_gateway_paths.py streamlit   # notebook/st-gw/task-pXXX[/web…/user]
  python3 notebook_gateway_paths.py dash        # /notebook/st-gw/task-pXXX/
  python3 notebook_gateway_paths.py base        # /notebook/st-gw/task-pXXX/
  python3 notebook_gateway_paths.py access_url  # https://host/notebook/st-gw/task-pXXX/
"""

from __future__ import annotations

import os
import re
import sys
from urllib.parse import urlparse

_TASK_SEGMENT_IN_PATH_RE = re.compile(r"/task-[^/]+", re.IGNORECASE)
_EXECD_PATH_SUFFIX_RE = re.compile(r"/execd/.*$", re.IGNORECASE)

# ``NOTEBOOK_GATEWAY_URL`` — full gateway URL from ``extra_port_list[].url`` (per slot).
# ``DCS_OPENSANDBOX_URL`` — platform default (task root / execd base).
_ENV_KEYS = ("NOTEBOOK_GATEWAY_URL", "DCS_OPENSANDBOX_URL")


def resolve_opensandbox_url() -> str:
    for key in _ENV_KEYS:
        raw = (os.environ.get(key) or "").strip().rstrip("/")
        if raw:
            return raw
    return ""


def notebook_base_path_from_opensandbox_url(url: str) -> str:
    """``/notebook/st-gw/task-pXXX/`` or ``…/task-pXXX/web…/user/`` (leading + trailing slash).

    Strips ``/execd/…`` first, then keeps the full URL path (including ``extra_port_list``
    slot segments such as ``/web/{user}`` or ``/web1/{user}``). Legacy task-root URLs stop at ``/task-…``.
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    path = (urlparse(raw).path or "").rstrip("/")
    path = _EXECD_PATH_SUFFIX_RE.sub("", path)
    m = _TASK_SEGMENT_IN_PATH_RE.search(path)
    if not m:
        return ""
    base = path
    if not base.startswith("/"):
        return ""
    return base + "/"


def origin_from_opensandbox_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


def streamlit_base_url_path(url: str | None = None) -> str:
    """Streamlit ``--server.baseUrlPath`` (no leading/trailing slashes)."""
    base = notebook_base_path_from_opensandbox_url(url or resolve_opensandbox_url())
    return base.strip("/")


def dash_requests_pathname_prefix(url: str | None = None) -> str:
    """Dash ``requests_pathname_prefix`` (leading + trailing slash)."""
    base = notebook_base_path_from_opensandbox_url(url or resolve_opensandbox_url())
    if not base:
        return "/"
    return base if base.endswith("/") else base + "/"


def notebook_access_url(url: str | None = None) -> str:
    raw = (url or resolve_opensandbox_url()).strip().rstrip("/")
    if not raw:
        return ""
    origin = origin_from_opensandbox_url(raw)
    base = notebook_base_path_from_opensandbox_url(raw)
    if not origin or not base:
        return ""
    return origin + base


def main(argv: list[str] | None = None) -> int:
    args = (argv if argv is not None else sys.argv[1:]) or ["streamlit"]
    mode = args[0].strip().lower()
    url = resolve_opensandbox_url()
    if not url:
        print(
            "DCS_OPENSANDBOX_URL is not set in the container environment.",
            file=sys.stderr,
        )
        return 1

    if mode == "streamlit":
        out = streamlit_base_url_path(url)
    elif mode in {"dash", "dash_prefix"}:
        out = dash_requests_pathname_prefix(url)
    elif mode == "base":
        out = notebook_base_path_from_opensandbox_url(url)
    elif mode == "access_url":
        out = notebook_access_url(url)
    else:
        print(f"unknown mode: {mode!r}", file=sys.stderr)
        return 2

    if not out:
        print(f"cannot parse notebook gateway path from {url!r}", file=sys.stderr)
        return 1
    print(out, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
