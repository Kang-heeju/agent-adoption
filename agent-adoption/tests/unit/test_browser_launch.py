import pytest

from agent_adoption.browser_launch import BROWSER_ENV, launch_options


def test_default_is_installed_chrome_with_its_sandbox() -> None:
    assert launch_options({}) == {"channel": "chrome", "chromium_sandbox": True}


def test_bundled_chromium_keeps_the_sandbox_on() -> None:
    options = launch_options({BROWSER_ENV: "chromium"})
    assert options == {"chromium_sandbox": True}


@pytest.mark.parametrize("value", [" Chrome ", "CHROME"])
def test_the_choice_ignores_case_and_spaces(value: str) -> None:
    assert launch_options({BROWSER_ENV: value})["channel"] == "chrome"


def test_an_unknown_browser_is_refused() -> None:
    with pytest.raises(ValueError, match=BROWSER_ENV):
        launch_options({BROWSER_ENV: "firefox"})
