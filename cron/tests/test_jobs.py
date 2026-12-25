from datetime import datetime

import pytest

from .conftest import JOB, on_plan


def create(client, person, **changes):
    return client.post("/api/v1/jobs", json={**JOB, **changes}, headers=person.headers)


def test_creating_a_job_schedules_its_first_run(client, person):
    response = create(client, person)
    assert response.status_code == 201
    job = response.json()["data"]
    assert len(job["id"]) == 10
    assert job["name"] == "Ping my site"
    assert job["method"] == "GET"
    assert job["headers"] == {}
    assert job["timezone"] == "UTC"
    assert job["enabled"] is True
    first = datetime.fromisoformat(job["next_run_at"])
    assert first.minute % 15 == 0 and first.second == 0


def test_people_only_see_their_own_jobs(client, person, other):
    mine = create(client, person).json()["data"]
    create(client, other, name="Theirs")

    listed = client.get("/api/v1/jobs", headers=person.headers).json()["data"]
    assert [job["id"] for job in listed] == [mine["id"]]

    for method in ("get", "patch", "delete"):
        kwargs = {"json": {"name": "Taken"}} if method == "patch" else {}
        response = getattr(client, method)(f"/api/v1/jobs/{mine['id']}", headers=other.headers, **kwargs)
        assert response.status_code == 404
        assert response.json()["message"] == "There is no Cron Job with this id."


def test_the_free_plan_allows_three_jobs(client, person):
    for i in range(3):
        assert create(client, person, name=f"Job {i}").status_code == 201
    response = create(client, person, name="One more")
    assert response.status_code == 403
    assert response.json()["message"] == "Your plan allows 3 Cron Jobs. Delete one to add another."


def test_the_free_plan_runs_at_most_every_15_minutes(client, person):
    response = create(client, person, schedule="*/5 * * * *")
    assert response.status_code == 400
    assert response.json()["message"] == "On your plan a Cron Job can run at most once every 15 minutes."
    # Two runs close together inside an hour count too.
    assert create(client, person, schedule="0,10 * * * *").status_code == 400


def test_starter_and_premium_allow_more_often(client, db, person, other):
    on_plan(db, person, "STARTER")
    assert create(client, person, schedule="*/5 * * * *").status_code == 201
    assert create(client, person, schedule="* * * * *").status_code == 400

    on_plan(db, other, "PREMIUM")
    assert create(client, other, schedule="* * * * *").status_code == 201


def test_limits_says_what_the_plan_allows(client, db, person):
    on_plan(db, person, "STARTER")
    create(client, person)
    response = client.get("/api/v1/limits", headers=person.headers)
    assert response.json()["data"] == {"plan": "STARTER", "jobs": 25, "min_interval_minutes": 5, "used": 1}


@pytest.mark.parametrize(
    ("schedule", "message"),
    [
        ("*/15 * * *", "A schedule needs 5 fields"),
        ("0 */15 * * * *", "A schedule needs 5 fields"),
        ("61 * * * *", "isn't a valid cron expression"),
        ("@reboot", "isn't a schedule this service runs"),
        ("0 0 30 2 *", "never runs"),
    ],
)
def test_a_bad_schedule_says_what_is_wrong(client, person, schedule, message):
    response = create(client, person, schedule=schedule)
    assert response.status_code == 400
    assert message in response.json()["message"]


def test_schedules_are_tidied_and_macros_written_out(client, person):
    assert create(client, person, schedule="  0   9 * * 1-5 ").json()["data"]["schedule"] == "0 9 * * 1-5"
    assert create(client, person, schedule="@hourly").json()["data"]["schedule"] == "0 * * * *"


def test_the_schedule_is_read_in_its_time_zone(client, person):
    job = create(client, person, schedule="0 9 * * *", timezone="Asia/Kolkata").json()["data"]
    first = datetime.fromisoformat(job["next_run_at"])
    # 9:00 in India is 3:30 in UTC.
    assert (first.hour, first.minute) == (3, 30)

    response = create(client, person, timezone="Mars/Olympus")
    assert response.status_code == 400
    assert "isn't a time zone" in response.json()["message"]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("ftp://example.com/file", "must start with http:// or https://"),
        ("https://", "has no host"),
        ("http://localhost:3000/", "only call public addresses"),
        ("http://api.localhost/", "only call public addresses"),
        ("http://127.0.0.1/", "only call public addresses"),
        ("http://10.1.2.3/", "only call public addresses"),
        ("http://192.168.0.10/", "only call public addresses"),
        ("http://169.254.169.254/latest/meta-data/", "only call public addresses"),
        ("http://[::1]/", "only call public addresses"),
        ("http://[::ffff:127.0.0.1]/", "only call public addresses"),
        ("http://intranet/", "full host name"),
        ("https://user:pass@example.com/", "credentials in a header"),
        ("https://example.com:notaport/", "isn't valid"),
    ],
)
def test_a_url_must_be_public(client, person, url, message):
    response = create(client, person, url=url)
    assert response.status_code == 400
    assert message in response.json()["message"]


def test_headers_and_body_are_kept(client, person):
    job = create(
        client,
        person,
        method="POST",
        headers={"Authorization": "Bearer abc", "Content-Type": "application/json"},
        body='{"ping": true}',
    ).json()["data"]
    assert job["headers"] == {"Authorization": "Bearer abc", "Content-Type": "application/json"}
    assert job["body"] == '{"ping": true}'


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"headers": {"Host": "evil.example"}}, "is set for you"),
        ({"headers": {"Bad Name": "x"}}, "isn't a valid header name"),
        ({"headers": {"X-Test": "a\r\nInjected: yes"}}, "has a line break"),
        ({"headers": {"X-Test": "1", "x-test": "2"}}, "is there twice"),
        ({"body": "hello"}, "A GET request can't have a body."),
        ({"method": "CONNECT"}, '"method" must be GET, POST, PUT, PATCH, DELETE or HEAD.'),
        ({"name": ""}, '"name" can\'t be empty.'),
        ({"name": "   "}, "A Cron Job needs a name."),
        ({"colour": "blue"}, '"colour" isn\'t a field of a Cron Job.'),
        ({"enabled": "maybe"}, '"enabled" has the wrong type.'),
    ],
)
def test_a_bad_field_says_what_is_wrong(client, person, changes, message):
    response = create(client, person, **changes)
    assert response.status_code == 400
    assert message in response.json()["message"]


def test_a_missing_field_is_named(client, person):
    response = client.post("/api/v1/jobs", json={"name": "No URL", "schedule": "@daily"}, headers=person.headers)
    assert response.status_code == 400
    assert response.json()["message"] == '"url" is required.'


def test_a_body_that_isnt_json_is_refused(client, person):
    response = client.post(
        "/api/v1/jobs", content="{not json", headers={**person.headers, "Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert response.json()["message"] == "The request body isn't valid JSON."


def test_a_very_large_request_is_refused(client, person):
    response = create(client, person, method="POST", body="x" * 70_000)
    assert response.status_code == 413


def test_pausing_and_resuming(client, person):
    job = create(client, person).json()["data"]
    paused = client.patch(f"/api/v1/jobs/{job['id']}", json={"enabled": False}, headers=person.headers).json()["data"]
    assert paused["enabled"] is False
    assert paused["next_run_at"] is None

    resumed = client.patch(f"/api/v1/jobs/{job['id']}", json={"enabled": True}, headers=person.headers).json()["data"]
    assert resumed["next_run_at"] is not None


def test_changing_the_schedule_checks_the_plan_again(client, db, person):
    job = create(client, person).json()["data"]
    response = client.patch(f"/api/v1/jobs/{job['id']}", json={"schedule": "*/5 * * * *"}, headers=person.headers)
    assert response.status_code == 400

    changed = client.patch(f"/api/v1/jobs/{job['id']}", json={"schedule": "@hourly"}, headers=person.headers)
    assert changed.json()["data"]["schedule"] == "0 * * * *"
    assert datetime.fromisoformat(changed.json()["data"]["next_run_at"]).minute == 0


def test_renaming_still_works_after_a_plan_gets_smaller(client, db, person):
    on_plan(db, person, "PREMIUM")
    job = create(client, person, schedule="* * * * *").json()["data"]
    db.execute("UPDATE public.users SET plan = 'FREE' WHERE user_id = %s", (person.id,))

    response = client.patch(f"/api/v1/jobs/{job['id']}", json={"name": "Renamed"}, headers=person.headers)
    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Renamed"
    assert response.json()["data"]["next_run_at"] == job["next_run_at"]


def test_a_change_is_checked_like_a_new_job(client, person):
    job = create(client, person, method="POST", body="hi").json()["data"]
    response = client.patch(f"/api/v1/jobs/{job['id']}", json={"method": "GET"}, headers=person.headers)
    assert response.status_code == 400
    assert response.json()["message"] == "A GET request can't have a body."

    cleared = client.patch(f"/api/v1/jobs/{job['id']}", json={"method": "GET", "body": None}, headers=person.headers)
    assert cleared.status_code == 200
    assert cleared.json()["data"]["body"] is None

    response = client.patch(f"/api/v1/jobs/{job['id']}", json={"url": None}, headers=person.headers)
    assert response.json()["message"] == '"url" can\'t be empty.'


def test_deleting_a_job(client, person):
    job = create(client, person).json()["data"]
    response = client.delete(f"/api/v1/jobs/{job['id']}", headers=person.headers)
    assert response.json() == {"status": "success", "data": {"id": job["id"]}}
    assert client.get(f"/api/v1/jobs/{job['id']}", headers=person.headers).status_code == 404
    assert client.delete(f"/api/v1/jobs/{job['id']}", headers=person.headers).status_code == 404


def test_a_schedule_can_be_previewed(client, person):
    response = client.get(
        "/api/v1/schedule", params={"expression": "@daily", "timezone": "UTC"}, headers=person.headers
    )
    data = response.json()["data"]
    assert data["schedule"] == "0 0 * * *"
    runs = [datetime.fromisoformat(run) for run in data["next_runs"]]
    assert len(runs) == 3
    assert all((run.hour, run.minute) == (0, 0) for run in runs)
