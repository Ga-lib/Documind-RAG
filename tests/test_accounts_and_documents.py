"""Accounts, document lifecycle and user isolation against a real Postgres database."""
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config.settings import settings
from app.main import app
from app.rag.generator.generator import GeneratedAnswer, Generator
from app.services import account_service, user_document_service, user_qa_service

DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL, reason="Set TEST_DATABASE_URL to run the database tests."
)
PASSWORD = "correct-horse-battery"


class FakeEmbedder:
    """Counts two words, so similar texts get similar vectors without a model download."""

    def _vector(self, text):
        return [text.lower().count("apple") + 0.01, text.lower().count("rocket") + 0.01]

    def embed_texts(self, texts):
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        return self._vector(text)


def make_pdf(text):
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 200] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "database_url", DATABASE_URL)
    monkeypatch.setattr(user_document_service, "Embedder", FakeEmbedder)
    monkeypatch.setattr(user_qa_service, "Embedder", FakeEmbedder)
    monkeypatch.setattr(
        Generator, "generate", lambda self, question, chunks: GeneratedAnswer("An answer.", chunks)
    )
    client = TestClient(app)
    client.get("/auth/me", headers={"Authorization": "Bearer warm-up"})
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("truncate users, rate_limits cascade")
    return client


def _account(client):
    email = f"{uuid4().hex}@example.com"
    response = client.post("/auth/signup", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201
    return email, {"Authorization": f"Bearer {response.json()['access_token']}"}


def _upload(client, headers, name="apples.pdf", text="All about apple trees"):
    return client.post(
        "/upload", files={"file": (name, make_pdf(text), "application/pdf")}, headers=headers
    )


def _documents(client, headers):
    return client.get("/documents", headers=headers).json()["documents"]


def test_sign_in_and_sign_out(client):
    email, _ = _account(client)
    session = client.post("/auth/login", json={"email": email.upper(), "password": PASSWORD})
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}
    assert client.get("/auth/me", headers=headers).json()["email"] == email
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_bad_credentials(client):
    email, _ = _account(client)
    login = lambda **body: client.post("/auth/login", json=body)
    wrong = login(email=email, password="wrong-password")
    unknown = login(email="nobody@example.com", password="wrong-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert client.post("/auth/signup", json={"email": email, "password": PASSWORD}).status_code == 409
    for _ in range(account_service.LOGIN_LIMIT - 1):
        login(email=email, password="wrong-password")
    assert login(email=email, password=PASSWORD).status_code == 429


@pytest.mark.parametrize("method,path", [("get", "/documents"), ("post", "/upload"), ("delete", f"/documents/{uuid4()}")])
def test_private_routes_need_a_session(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_upload_ask_and_delete(client):
    _, headers = _account(client)
    assert _upload(client, headers).status_code == 200
    assert _upload(client, headers, "rockets.pdf", "All about rocket engines").status_code == 200
    answer = client.post("/ask", json={"question": "rocket?"}, headers=headers).json()
    assert [source["filename"] for source in answer["sources"]] == ["rockets.pdf", "apples.pdf"]
    apples = next(d["id"] for d in _documents(client, headers) if d["filename"] == "apples.pdf")
    filtered = client.post(
        "/ask", json={"question": "rocket?", "source_document_id": apples}, headers=headers
    ).json()
    assert [source["filename"] for source in filtered["sources"]] == ["apples.pdf"]
    assert client.delete(f"/documents/{apples}", headers=headers).status_code == 200
    assert [d["filename"] for d in _documents(client, headers)] == ["rockets.pdf"]


def test_duplicates_empty_pdfs_and_quota(client, monkeypatch):
    _, headers = _account(client)
    assert _upload(client, headers).status_code == 200
    assert _upload(client, headers, text="Different").status_code == 409
    assert _upload(client, headers, name="copy.pdf").status_code == 409
    assert _upload(client, headers, "blank.pdf", "").status_code == 422
    monkeypatch.setattr(settings, "max_documents_per_user", 1)
    assert "up to 1" in _upload(client, headers, "new.pdf", "New").json()["detail"]


def test_users_cannot_reach_each_other(client):
    _, owner = _account(client)
    _, stranger = _account(client)
    _upload(client, owner)
    document_id = _documents(client, owner)[0]["id"]
    assert _documents(client, stranger) == []
    asked = client.post(
        "/ask", json={"question": "apple", "source_document_id": document_id}, headers=stranger
    )
    assert asked.json()["sources"] == []
    assert client.delete(f"/documents/{document_id}", headers=stranger).status_code == 404
    assert len(_documents(client, owner)) == 1


def test_daily_question_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "max_questions_per_day", 1)
    _, headers = _account(client)
    ask = lambda: client.post("/ask", json={"question": "apple"}, headers=headers).status_code
    assert [ask(), ask()] == [200, 429]


@pytest.mark.parametrize("url", ["", "postgresql://nobody@127.0.0.1:1/none"])
def test_missing_database_answers_503(client, monkeypatch, url):
    monkeypatch.setattr(settings, "database_url", url)
    headers = {"Authorization": "Bearer anything"}
    assert client.get("/documents", headers=headers).status_code == 503
    assert client.get("/health").status_code == 200
