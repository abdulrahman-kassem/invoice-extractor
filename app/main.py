"""FastAPI application for invoice text extraction."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .config import settings
from .models import ExtractRequest, HealthResponse, Invoice
from .service import extract

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_UPLOAD_BYTES = 200_000

app = FastAPI(
    title="Invoice Extractor API",
    version="0.1.0",
    summary="Turn invoice text into validated JSON.",
    description=(
        "Send the text of an invoice in Arabic or English and get a structured record "
        "with line items, totals and the checks that were run against them. "
        "Runs without any API key; set LLM_API_KEY to fill gaps with a model."
    ),
)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    return HealthResponse(status="ok", llm_enabled=settings.llm_enabled)


@app.post("/extract", response_model=Invoice, tags=["extraction"])
def extract_text(payload: ExtractRequest) -> Invoice:
    return extract(payload.text, use_llm=payload.use_llm)


@app.post("/extract/file", response_model=Invoice, tags=["extraction"])
async def extract_file(file: UploadFile = File(...), use_llm: bool = False) -> Invoice:
    name = (file.filename or "").lower()
    if not name.endswith((".txt", ".md")):
        raise HTTPException(status_code=400, detail="Upload a .txt or .md file with the invoice text.")
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_UPLOAD_BYTES} bytes.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded text.")
    return extract(text, use_llm=use_llm)


@app.get("/schema", tags=["extraction"])
def schema() -> dict:
    """JSON Schema of the response, useful for building typed clients."""
    return Invoice.model_json_schema()
