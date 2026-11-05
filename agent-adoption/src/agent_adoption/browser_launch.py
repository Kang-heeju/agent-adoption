"""Which browser opens the pages we collect (week 5, security).

The renderer opens arbitrary third-party pages, so the browser must carry the
latest security fixes and run inside Chrome's sandbox. Playwright's bundled
Chromium lags stable fixes (1.64.1 ships 156.0.8078.4; the critical
CVE-2026-118306 was fixed in 156.0.8078.73) and Playwright turns the sandbox
off by default. So the default is the installed, auto-updated Chrome with the
sandbox on. `AGENT_ADOPTION_BROWSER=chromium` picks the bundled build where
Chrome is not installed (a server, CI); the sandbox stays on there too.
"""

import os
from collections.abc import Mapping

from playwright.async_api import Browser, Playwright

BROWSER_ENV = "AGENT_ADOPTION_BROWSER"
_CHOICES: Mapping[str, dict[str, object]] = {
    "chrome": {"channel": "chrome"},
    "chromium": {},
}


def launch_options(env: Mapping[str, str]) -> dict[str, object]:
    choice = env.get(BROWSER_ENV, "chrome").strip().lower()
    if choice not in _CHOICES:
        raise ValueError(f"{BROWSER_ENV}는 {' 또는 '.join(_CHOICES)}여야 합니다: {choice}")
    return {**_CHOICES[choice], "chromium_sandbox": True}


async def launch_browser(playwright: Playwright) -> Browser:
    return await playwright.chromium.launch(**launch_options(os.environ))  # type: ignore[arg-type]
