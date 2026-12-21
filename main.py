import sqlite3
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from pypdf import PdfReader

DB_PATH = Path("documentos.db")

app = FastAPI(title="Asistente de documentos")


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                content_type TEXT,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


def extract_text(filename: str, content: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        return content.decode("utf-8", errors="replace")
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raise HTTPException(status_code=400, detail="Solo se admiten archivos .txt o .pdf")


@app.post("/documents", status_code=201)
async def upload_document(file: UploadFile = File(...)):
    content = await file.read()
    text = extract_text(file.filename or "sin-nombre", content).strip()
    if not text:
        raise HTTPException(status_code=400, detail="No se ha podido extraer texto del documento")

    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO documents (filename, content_type, text, created_at) VALUES (?, ?, ?, ?)",
            (file.filename, file.content_type, text, created_at),
        )
        document_id = cursor.lastrowid

    return {"id": document_id, "filename": file.filename, "characters": len(text)}


@app.get("/documents")
def list_documents():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, filename, content_type, LENGTH(text) AS characters, created_at FROM documents ORDER BY id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/documents/{document_id}")
def get_document(document_id: int):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id, filename, content_type, text, created_at FROM documents WHERE id = ?",
            (document_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return dict(row)
