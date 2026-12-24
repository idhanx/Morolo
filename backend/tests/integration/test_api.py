"""The whole pipeline through the API, on a real PostgreSQL database."""

import io
import os
from pathlib import Path
from uuid import uuid4

import psycopg2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from jose import jwt
from pdfminer.high_level import extract_text
from sqlalchemy import text

from backend.core.config import settings
from backend.core.storage import get_storage_client
from backend.samples import SAMPLES, sample_path
from backend.services.redaction_engine import RedactionEngine, RedactionIncompleteError
from backend.tasks import processing_tasks
from backend.tasks.db import get_session

FORM_VALUES = [
    "Rajesh Kumar", "9999 0000 1119", "ZZZPK1234Z", "MH0220190000123",
    "rajesh.kumar@example.com", "98765 00000",
]


@pytest.fixture(scope="module")
def client():
    try:
        psycopg2.connect(settings.DATABASE_URL.replace("+asyncpg", ""), connect_timeout=3).close()
    except psycopg2.OperationalError:
        if os.getenv("CI"):
            raise
        pytest.skip("PostgreSQL is not available; set TEST_DATABASE_URL")
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    command.upgrade(config, "head")
    from backend.main import app

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    with get_session() as session:
        session.execute(text("TRUNCATE users CASCADE"))
        session.commit()


@pytest.fixture
def sign_in(client, monkeypatch):
    from backend.api.middleware import limiter

    monkeypatch.setattr(limiter, "enabled", False)

    def _sign_in() -> dict:
        response = client.post(
            "/auth/register",
            json={"username": f"user-{uuid4().hex[:10]}", "password": "correct horse"},
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _sign_in


def upload(client, headers, name="employee-form.pdf") -> str:
    files = {"file": (name, sample_path(name).read_bytes())}
    response = client.post("/upload", files=files, headers=headers)
    assert response.status_code == 202, response.text
    return response.json()["doc_id"]


def redact(client, headers, doc_id, level="FULL") -> dict:
    body = {"doc_id": doc_id, "redaction_level": level}
    response = client.post("/redact", json=body, headers=headers)
    assert response.status_code == 202, response.text
    return client.get(f"/status/{doc_id}", headers=headers).json()


def test_login(client, sign_in):
    name = f"user-{uuid4().hex[:10]}"
    account = {"username": name, "password": "correct horse"}
    assert client.post("/auth/register", json=account).status_code == 201
    assert client.post("/auth/register", json=account).status_code == 409
    assert client.post("/auth/login", json=account).status_code == 200
    for wrong in ({**account, "password": "wrong"}, {**account, "username": "nobody"}):
        assert client.post("/auth/login", json=wrong).status_code == 401


@pytest.mark.parametrize("level", ["LIGHT", "FULL", "SYNTHETIC"])
def test_upload_detect_redact_download(client, sign_in, level):
    headers = sign_in()
    doc_id = upload(client, headers)
    status = client.get(f"/status/{doc_id}", headers=headers).json()
    assert status["status"] == "PII_DETECTED"
    assert status["risk_band"] == "CRITICAL"
    assert set(status["pii_summary"]) == {
        "PERSON", "AADHAAR", "PAN", "DRIVING_LICENSE", "EMAIL", "PHONE",
    }

    assert redact(client, headers, doc_id, level)["status"] == "COMPLETED"
    response = client.get(f"/documents/{doc_id}/download", headers=headers)
    pdf_text = extract_text(io.BytesIO(response.content))
    shown = client.get(f"/documents/{doc_id}/text", headers=headers).json()
    for value in FORM_VALUES:
        assert value in shown["original"]
        assert value not in shown["redacted"]
        assert value not in pdf_text

    actions = [a["action"] for a in client.get(f"/audit/{doc_id}", headers=headers).json()]
    assert actions == [
        "UPLOAD", "EXTRACT_TEXT", "DETECT_PII", "REDACT", "REDACT", "DOWNLOAD", "VIEW_TEXT",
    ]


@pytest.mark.parametrize("name", SAMPLES)
def test_every_sample_completes(client, sign_in, name):
    headers = sign_in()
    response = client.post(f"/samples/{name}", headers=headers)
    status = redact(client, headers, response.json()["doc_id"])
    assert status["status"] == "COMPLETED"


def test_status_never_contains_document_text(client, sign_in):
    headers = sign_in()
    doc_id = upload(client, headers)
    body = client.get(f"/status/{doc_id}", headers=headers).text
    assert not any(value in body for value in FORM_VALUES)


def test_entities_and_risk_filter_carry_no_values(client, sign_in):
    headers = sign_in()
    doc_id = upload(client, headers)
    entities = client.get(f"/documents/{doc_id}/entities", headers=headers)
    assert len(entities.json()) == 6
    assert not any(value in entities.text for value in FORM_VALUES)
    for band, expected in (("CRITICAL", [doc_id]), ("LOW", [])):
        rows = client.get(f"/documents?risk_band={band}", headers=headers).json()
        assert [row["id"] for row in rows] == expected


def requests_for(doc_id):
    return [
        ("GET", f"/documents/{doc_id}/entities", None),
        ("GET", f"/status/{doc_id}", None),
        ("GET", f"/documents/{doc_id}/text", None),
        ("GET", f"/documents/{doc_id}/download?version=original", None),
        ("GET", f"/risk-score/{doc_id}", None),
        ("GET", f"/audit/{doc_id}", None),
        ("POST", "/redact", {"doc_id": doc_id, "redaction_level": "FULL"}),
        ("DELETE", f"/documents/{doc_id}", None),
    ]


def test_another_user_cannot_reach_a_document(client, sign_in):
    owner, stranger = sign_in(), sign_in()
    doc_id = upload(client, owner)
    for method, path, body in requests_for(doc_id):
        assert client.request(method, path, json=body, headers=stranger).status_code == 404, path
    assert client.get("/documents", headers=stranger).json() == []
    assert client.get(f"/status/{doc_id}", headers=owner).status_code == 200


def test_sign_in_is_required_everywhere(client):
    paths = requests_for(str(uuid4())) + [
        ("GET", "/documents", None), ("POST", "/samples/employee-form.pdf", None),
    ]
    forged = jwt.encode({"sub": str(uuid4())}, "change-this-secret-key-in-production")
    for headers in ({}, {"Authorization": f"Bearer {forged}"}):
        for method, path, body in paths:
            assert client.request(method, path, json=body, headers=headers).status_code == 401
        files = {"file": ("a.pdf", b"%PDF")}
        assert client.post("/upload", files=files, headers=headers).status_code == 401


def test_same_file_is_shared_with_no_one_else(client, sign_in):
    first, second = sign_in(), sign_in()
    doc_id = upload(client, first)
    assert upload(client, first) == doc_id
    assert upload(client, second) != doc_id


def test_delete_removes_files_and_rows(client, sign_in):
    headers = sign_in()
    doc_id = upload(client, headers)
    redact(client, headers, doc_id)
    assert client.delete(f"/documents/{doc_id}", headers=headers).status_code == 204
    assert client.get(f"/status/{doc_id}", headers=headers).status_code == 404
    left = list((get_storage_client().storage_path / "documents" / doc_id).glob("*"))
    assert left == []
    with get_session() as session:
        for table in ("pii_entities", "audit_logs", "redaction_reports"):
            query = text(f"SELECT count(*) FROM {table} WHERE job_id = :id")
            assert session.execute(query, {"id": doc_id}).scalar() == 0


def test_incomplete_redaction_is_not_released(client, sign_in, monkeypatch):
    def fail(*args, **kwargs):
        raise RedactionIncompleteError("Personal data was still detectable after redaction")

    monkeypatch.setattr(RedactionEngine, "redact_and_verify", fail)
    headers = sign_in()
    doc_id = upload(client, headers)
    status = redact(client, headers, doc_id)
    assert status["status"] == "FAILED"
    assert "still detectable" in status["error"]
    assert client.get(f"/documents/{doc_id}/download", headers=headers).status_code == 409


def test_temporary_error_is_retried(client, sign_in, monkeypatch):
    real, calls = processing_tasks.DocumentProcessor.extract_text, []

    def flaky(self, *args):
        calls.append(1)
        if len(calls) < 3:
            raise OSError("temporary")
        return real(self, *args)

    monkeypatch.setattr(processing_tasks.DocumentProcessor, "extract_text", flaky)
    headers = sign_in()
    doc_id = upload(client, headers)
    assert client.get(f"/status/{doc_id}", headers=headers).json()["status"] == "PII_DETECTED"
    assert len(calls) == 3


def test_running_a_task_twice_changes_nothing(client, sign_in):
    headers = sign_in()
    doc_id = upload(client, headers)
    before = client.get(f"/risk-score/{doc_id}", headers=headers).json()
    processing_tasks.extract_text_task(doc_id)
    processing_tasks.detect_pii_task(doc_id)
    assert client.get(f"/risk-score/{doc_id}", headers=headers).json() == before


@pytest.mark.parametrize(
    "name, data, code",
    [
        ("a.exe", b"MZ", 415),
        ("a.pdf", b"", 400),
        ("a.pdf", b"not a pdf", 400),
        ("a.docx", b"PK\x03\x04 not a word file", 400),
        ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024), 413),
    ],
)
def test_bad_files_are_refused(client, sign_in, name, data, code):
    response = client.post("/upload", files={"file": (name, data)}, headers=sign_in())
    assert response.status_code == code


def test_damaged_file_fails_with_a_clear_message(client, sign_in):
    headers = sign_in()
    files = {"file": ("a.pdf", b"%PDF-1.4 broken")}
    doc_id = client.post("/upload", files=files, headers=headers).json()["doc_id"]
    status = client.get(f"/status/{doc_id}", headers=headers).json()
    assert status["status"] == "FAILED"
    assert "could not be read" in status["error"]


def test_demo_mode_accepts_samples_only(client, sign_in, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    token = client.post("/auth/guest").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    files = {"file": ("a.pdf", sample_path("employee-form.pdf").read_bytes())}
    assert client.post("/upload", files=files, headers=headers).status_code == 403
    assert client.post("/samples/employee-form.pdf", headers=headers).status_code == 202
    account = {"username": "someone", "password": "correct horse"}
    assert client.post("/auth/register", json=account).status_code == 403


def test_guest_names_are_reserved(client):
    account = {"username": "guest-abc", "password": "correct horse"}
    assert client.post("/auth/register", json=account).status_code == 422


def test_guest_sign_in_is_off_by_default(client):
    assert client.post("/auth/guest").status_code == 404


def test_repeated_logins_are_rate_limited(client):
    body = {"username": "nobody", "password": "wrong"}
    codes = [client.post("/auth/login", json=body).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_migrations_match_the_models(client):
    command.check(Config(str(Path(__file__).parents[2] / "alembic.ini")))
