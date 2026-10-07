from pathlib import Path

from agent_adoption.models import GroundTruth
from agent_adoption.url_files import read_urls_file
from agent_adoption.urls import snapshot_key, validate_url

DEV_PAGES = Path(__file__).parents[2] / "samples" / "dev_pages.csv"


def test_dev_sample_pages_are_three_valid_public_urls() -> None:
    urls = read_urls_file(DEV_PAGES)
    assert len(urls) == 3
    assert len(set(urls)) == 3
    assert [validate_url(url) for url in urls] == urls


DEV_TRUTH = Path(__file__).parents[2] / "samples" / "dev_truth"


def test_dev_ground_truths_are_reviewed_and_cover_the_dev_pages() -> None:
    truths = [
        GroundTruth.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(DEV_TRUTH.glob("*.json"))
    ]
    assert {truth.url for truth in truths} == set(read_urls_file(DEV_PAGES))
    for truth, path in zip(truths, sorted(DEV_TRUTH.glob("*.json")), strict=True):
        assert path.stem == snapshot_key(truth.url)
        assert truth.facts
        assert all(fact.reviewed for fact in truth.facts)
