"""Tests run against a REAL PostgreSQL database named by TEST_DATABASE_URL.

WARNING: the test database is wiped (DROP SCHEMA public CASCADE) before every test,
so point TEST_DATABASE_URL at a disposable database, never at your real one.
"""
import os
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest

from app import create_app

TEST_URL = os.environ.get("TEST_DATABASE_URL")
SCHEMA = (Path(__file__).resolve().parent.parent / "db" / "schema.sql").read_text()



@pytest.fixture()
def db_url():
    if not TEST_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.execute(SCHEMA)
    return TEST_URL


@pytest.fixture()
def client(db_url):
    app = create_app({"DATABASE_URL": db_url, "TESTING": True})
    return app.test_client()


class World:
    """Small helper that builds data through the public API."""

    def __init__(self, client):
        self.c = client
        self.today = date.today()

    def post(self, url, body, expect=201):
        r = self.c.post(url, json=body)
        assert r.status_code == expect, r.get_json()
        return r.get_json()

    def program(self, name="Backend Engineering"):
        return self.post("/programs", {"name": name, "description": "d"})["id"]

    def cohort(self, program_id, name="Cohort 1"):
        return self.post(f"/programs/{program_id}/cohorts", {
            "name": name, "start_date": str(self.today - timedelta(days=60)),
            "end_date": str(self.today + timedelta(days=60))})["id"]

    def trainer(self, cohort_id, name="Jane"):
        t = self.post("/trainers", {"name": name, "email": f"{name.lower()}{cohort_id}@x.org"})
        self.post(f"/cohorts/{cohort_id}/trainers", {"trainer_id": t["id"]})
        return t["id"]

    def trainee(self, cohort_id, name="Paul", email=None):
        t = self.post("/trainees", {"name": name, "email": email or f"{name.lower()}@x.org"})
        self.post(f"/cohorts/{cohort_id}/enrollments", {"trainee_id": t["id"]})
        return t["id"]

    def klass(self, cohort_id, trainer_id, days_ago=10):
        return self.post(f"/cohorts/{cohort_id}/classes", {
            "class_date": str(self.today - timedelta(days=days_ago)),
            "topic": "T", "trainer_id": trainer_id})["id"]

    def mark(self, class_id, trainer_id, records, expect=200):
        r = self.c.put(f"/classes/{class_id}/attendance", json={"trainer_id": trainer_id, "records": records})
        assert r.status_code == expect, r.get_json()
        return r.get_json()


@pytest.fixture()
def world(client):
    return World(client)
