from datetime import datetime, timezone

import pandas as pd
import pytest

from bot.sources.linkedin import client


def test_settings_and_queries():
    settings = client.build_settings({"linkedin": {"search": {"keywords": ["python", "dev"], "locations": ["Brazil", "Remote"], "country": "brazil"}, "monitoring": {"interval_minutes": 2}}})
    queries = client.build_queries(settings, False, True)
    assert len(queries) == 4
    assert settings.interval_minutes == 15
    assert all("is_remote" not in q and "job_type" not in q and "easy_apply" not in q for q in queries)
    assert all(q["fetch_description"] for q in queries)


@pytest.mark.parametrize("search", [{}, {"keywords": ["x"], "results_wanted": 201}, {"keywords": ["x"], "country": "unknown"}])
def test_bad_settings(search):
    with pytest.raises(client.ConfigError):
        client.build_settings({"linkedin": {"search": search}})


def test_normalize_missing_values_and_workplace():
    job = client.normalize_row({"id": "li-123", "title": "Dev híbrido", "job_url": "https://x/a/?q=1", "company": pd.NA, "date_posted": "invalid", "emails": "a@x.com, b@y.com"}, datetime.now(timezone.utc))
    assert job["id"] == "li-123" and job["external_id"] == "123"
    assert job["job_url"] == "https://x/a" and job["company"] is None
    assert job["published_at"] is None and job["workplace_type"] == "hybrid"
    assert job["emails"] == ["a@x.com", "b@y.com"]
    assert client.normalize_row({"id": "li-1"}, datetime.now(timezone.utc)) is None


def test_search_retries_and_marks_easy_apply():
    settings = client.build_settings({"linkedin": {"search": {"keywords": ["python"]}}})
    waits = []
    calls = []
    def scrape(**kwargs):
        calls.append(kwargs)
        frame = pd.DataFrame([{"id": "li-1", "title": "Dev", "job_url": "https://x/1"}])
        if len(calls) == 1:
            frame.attrs["errors"] = {"linkedin": "429 blocked"}
        return frame
    result = client.search(settings, scrape=scrape, sleep=waits.append)
    assert waits == [30] and result.blocked
    assert len(result.jobs) == 1 and result.jobs[0]["easy_apply"] is True


def test_application_url():
    class Response:
        text = '<code id="applyUrl"><!--https://linkedin.com/apply?url=https%3A%2F%2Fcompany.com%2Fjob--></code>'
        def raise_for_status(self): pass
    url, error = client.fetch_application_url("https://linkedin.com/job", http_get=lambda *a, **k: Response())
    assert url == "https://company.com/job" and error is None


@pytest.mark.parametrize("value,expected", [("Remoto", "remote"), ("home office", "remote"), ("hybrid remote", "hybrid"), ("São Paulo", None)])
def test_workplace(value, expected):
    assert client.detect_workplace(value, None, None) == expected


def test_missing_values_and_duplicate_records():
    settings = client.build_settings({"linkedin": {"search": {"keywords": ["x"], "detect_easy_apply": False}}})
    frame = pd.DataFrame([{"id": "li-1", "title": "Dev", "job_url": "https://x", "min_amount": float("nan"), "date_posted": pd.NaT}, {"id": "li-1", "title": "Dev", "job_url": "https://x"}, {"id": None}])
    result = client.search(settings, scrape=lambda **kw: frame)
    assert result.invalid == 1 and result.duplicates_in_batch == 1
    assert result.jobs[0]["salary_min"] is None and result.jobs[0]["published_at"] is None


def test_value_error_does_not_retry():
    settings = client.build_settings({"linkedin": {"search": {"keywords": ["x"], "detect_easy_apply": False}}})
    calls = []
    def scrape(**kwargs):
        calls.append(kwargs)
        raise ValueError("invalid")
    result = client.search(settings, scrape=scrape, sleep=lambda _: pytest.fail("unexpected retry"))
    assert len(calls) == 1 and result.errors == ["invalid"]


def test_external_application_error_and_missing_element():
    class Response:
        text = "<html></html>"
        def raise_for_status(self): pass
    assert client.fetch_application_url("https://x", lambda *a, **k: Response()) == (None, None)
    def fail(*args, **kwargs):
        raise OSError("offline")
    assert client.fetch_application_url("https://x", fail) == (None, "offline")
