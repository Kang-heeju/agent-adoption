from pathlib import Path

from agent_adoption.url_files import read_urls_file
from agent_adoption.urls import validate_url

DEV_PAGES = Path(__file__).parents[2] / "samples" / "dev_pages.csv"


def test_dev_sample_pages_are_three_valid_public_urls() -> None:
    urls = read_urls_file(DEV_PAGES)
    assert len(urls) == 3
    assert len(set(urls)) == 3
    assert [validate_url(url) for url in urls] == urls
