from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
client = TestClient(app)


def load(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "llm_enabled" in body


def test_extract_returns_the_invoice():
    response = client.post("/extract", json={"text": load("invoice_01_en.txt")})
    assert response.status_code == 200
    body = response.json()
    assert body["invoice_number"] == "INV-2026-0417"
    assert str(body["total"]) == "1140.00"
    assert body["needs_review"] is False
    assert len(body["checks"]) >= 6


def test_extract_flags_a_document_that_does_not_add_up():
    body = client.post("/extract", json={"text": load("invoice_03_mismatch.txt")}).json()
    assert body["needs_review"] is True
    assert body["confidence"] < 1.0


def test_file_upload_extracts_an_arabic_invoice():
    content = load("invoice_02_ar.txt").encode("utf-8")
    response = client.post(
        "/extract/file",
        files={"file": ("invoice.txt", content, "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["vendor"] == "عيادة النيل للرعاية الصحية"


def test_file_upload_rejects_other_types():
    response = client.post(
        "/extract/file",
        files={"file": ("invoice.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert response.status_code == 400


def test_text_that_is_too_short_is_rejected():
    assert client.post("/extract", json={"text": "short"}).status_code == 422


def test_schema_endpoint_describes_the_response():
    schema = client.get("/schema").json()
    assert "properties" in schema
    assert "needs_review" in schema["properties"]
    assert "line_items" in schema["properties"]
