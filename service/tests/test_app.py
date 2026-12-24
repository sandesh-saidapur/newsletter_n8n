"""Needs TEST_DATABASE_URL pointing at an empty, disposable database."""
import json
import os
import sys
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "service"))
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def client():
    os.environ["DATABASE_URL"] = URL
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS issue_items, issues, items, runs, sources CASCADE")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        conn.execute("INSERT INTO runs (finished_at, tokens) VALUES (now(), 1234)")
        for n in range(1, 7):
            conn.execute(
                "INSERT INTO items (url, title, source, relevance, novelty, scored_run_id) "
                "VALUES (%s, %s, 'test', %s, 5, 1)",
                [f"https://example.com/{n}", f"Item {n} <script>", 10 - n])
        conn.execute("INSERT INTO issues (run_id, draft, draft_unchecked) VALUES (1, 'checked', 'raw')")
        conn.execute(
            "INSERT INTO issue_items VALUES (1, 1, 1, 's', 's', %s, true, 'source')",
            [json.dumps(["a claim"])])
    from fastapi.testclient import TestClient
    from app import app
    return TestClient(app)


def test_review_page_escapes_feed_text(client):
    html = client.get("/issues/1").text
    assert "Item 1 &lt;script&gt;" in html and "<script>" not in html
    assert "a claim" in html


def test_approve_with_edits_happens_once(client):
    data = {"action": "approve", "text": "edited", "unchecked": "2", "checked": "0"}
    assert client.post("/issues/1", data=data).status_code == 200
    assert "approved" in client.get("/issues/1").text
    assert client.post("/issues/1", data={"action": "reject"}).status_code == 409


def test_cross_site_post_is_refused(client):
    response = client.post("/issues/1", data={"action": "reject"},
                           headers={"origin": "https://evil.example"})
    assert response.status_code == 403


def test_precision_needs_a_fully_labelled_top_five(client):
    for item in range(1, 5):
        client.post(f"/label/{item}", data={"pick": "yes"})
    assert client.get("/metrics").json()["precision_at_5"] is None
    client.post("/label/5", data={"pick": "no"})
    metrics = client.get("/metrics").json()
    assert metrics["precision_at_5"] == 0.8
    assert metrics["issues"][0]["flagged"] == 1
