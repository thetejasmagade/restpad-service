from datetime import timedelta

import pytest

from app import routes, runner

from .conftest import JOB


@pytest.fixture
def calls(monkeypatch):
    made = []

    def call(url, method, headers, body):
        made.append(url)
        return runner.Outcome(204, True, 12, None, None)

    monkeypatch.setattr(routes.runner, "call", call)
    return made


def make_job(client, person, **changes):
    return client.post("/api/v1/jobs", json={**JOB, **changes}, headers=person.headers).json()["data"]


def test_run_now_calls_the_url_and_answers_with_the_run(client, person, calls):
    job = make_job(client, person, enabled=False)  # paused jobs can still be run by hand
    response = client.post(f"/api/v1/jobs/{job['id']}/run", headers=person.headers)
    assert response.status_code == 201
    run = response.json()["data"]
    assert calls == [JOB["url"]]
    assert (run["trigger"], run["ok"], run["status_code"], run["late"]) == ("manual", True, 204, False)

    listed = client.get("/api/v1/jobs", headers=person.headers).json()["data"]
    assert listed[0]["last_run"]["id"] == run["id"]


def test_run_now_is_limited_to_once_a_minute(client, db, person, calls):
    job = make_job(client, person)
    assert client.post(f"/api/v1/jobs/{job['id']}/run", headers=person.headers).status_code == 201
    again = client.post(f"/api/v1/jobs/{job['id']}/run", headers=person.headers)
    assert again.status_code == 429
    assert again.json()["message"].startswith("A Cron Job can be run by hand once a minute.")
    assert len(calls) == 1

    db.execute("UPDATE cron.runs SET started_at = started_at - %s", (timedelta(minutes=2),))
    assert client.post(f"/api/v1/jobs/{job['id']}/run", headers=person.headers).status_code == 201


def test_the_run_history_is_newest_first_and_private(client, db, person, other, calls):
    job = make_job(client, person)
    db.execute(
        """INSERT INTO cron.runs (job_id, trigger, scheduled_for, started_at, finished_at, ok, status_code)
           VALUES (%s, 'schedule', now() - interval '2 hours', now() - interval '2 hours', now(), true, 200),
                  (%s, 'schedule', now() - interval '1 hour', now() - interval '55 minutes', now(), false, 500)""",
        (job["id"], job["id"]),
    )
    history = client.get(f"/api/v1/jobs/{job['id']}/runs", headers=person.headers).json()["data"]
    assert [run["status_code"] for run in history] == [500, 200]
    assert [run["late"] for run in history] == [True, False]

    assert (
        client.get(f"/api/v1/jobs/{job['id']}/runs?limit=1", headers=person.headers).json()["data"][0]["status_code"]
        == 500
    )
    assert client.get(f"/api/v1/jobs/{job['id']}/runs?limit=0", headers=person.headers).status_code == 400
    assert client.get(f"/api/v1/jobs/{job['id']}/runs", headers=other.headers).status_code == 404
    assert client.post(f"/api/v1/jobs/{job['id']}/run", headers=other.headers).status_code == 404
    assert calls == []


def test_a_new_job_has_no_last_run_and_deleting_removes_its_runs(client, db, person, calls):
    job = make_job(client, person)
    assert job["last_run"] is None
    client.post(f"/api/v1/jobs/{job['id']}/run", headers=person.headers)
    client.delete(f"/api/v1/jobs/{job['id']}", headers=person.headers)
    assert db.execute("SELECT count(*) FROM cron.runs").fetchone()[0] == 0
