import uuid

from .conftest import token


def test_health_needs_no_sign_in(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "success", "data": {"ok": True}}


def test_a_request_without_a_token_is_refused(client):
    response = client.get("/api/v1/jobs")
    assert response.status_code == 401
    assert response.json() == {"status": "error", "message": "Authorization token required"}


def test_a_token_without_bearer_is_refused(client):
    response = client.get("/api/v1/jobs", headers={"Authorization": token(str(uuid.uuid4()))})
    assert response.status_code == 401
    assert response.json()["message"] == "Invalid token format"


def test_a_token_signed_with_another_secret_is_refused(client):
    bad = token(str(uuid.uuid4()), secret="another-secret-that-is-long-enough-for-hs256")
    response = client.get("/api/v1/jobs", headers={"Authorization": f"Bearer {bad}"})
    assert response.status_code == 401


def test_an_expired_token_is_refused(client):
    old = token(str(uuid.uuid4()), expires_in=-60)
    response = client.get("/api/v1/jobs", headers={"Authorization": f"Bearer {old}"})
    assert response.status_code == 401


def test_the_anon_key_is_refused(client):
    # Supabase's public anon key is signed with the same secret.
    anon = token(str(uuid.uuid4()), role="anon")
    response = client.get("/api/v1/jobs", headers={"Authorization": f"Bearer {anon}"})
    assert response.status_code == 401


def test_an_unknown_address_answers_in_the_usual_shape(client, person):
    response = client.get("/api/v1/nothing", headers=person.headers)
    assert response.status_code == 404
    assert response.json() == {"status": "error", "message": "There is nothing at this address for this method."}
