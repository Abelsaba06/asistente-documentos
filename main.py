import sqlite3
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from pypdf import PdfReader

from pydantic import BaseModel

from llm import ask

from fastapi.responses import FileResponse


DB_PATH = Path("documentos.db")

app = FastAPI(title="Asistente de documentos")

@app.get("/")
def home():
    return FileResponse("static/index.html")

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

def split_chunks(text: str, size: int = 800) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 1 > size and current:
            chunks.append(current)
            current = paragraph
        else:
            current = f"{current}\n{paragraph}".strip()
    if current:
        chunks.append(current)
    return chunks or [text]


def relevant_chunks(question: str, chunks: list[str], limit: int = 4) -> list[tuple[int, str]]:
    words = {w.lower() for w in question.split() if len(w) > 3}
    scored = [
        (sum(word in chunk.lower() for word in words), index, chunk)
        for index, chunk in enumerate(chunks, start=1)
    ]
    scored.sort(key=lambda item: item[0], reverse=True)
    return [(index, chunk) for _, index, chunk in scored[:limit]]


@app.post("/documents/{document_id}/summary")
def summarize_document(document_id: int):
    document = get_document(document_id)
    chunks = split_chunks(document["text"])
    context = "\n\n".join(f"[{i}] {chunk}" for i, chunk in enumerate(chunks, start=1))
    summary = ask(
        "Eres un asistente interno. Resume en español, en un párrafo breve, "
        "usando solo el documento. Cita los fragmentos con [n].",
        f"Documento:\n{context}",
    )
    return {"document_id": document_id, "summary": summary}


class Question(BaseModel):
    question: str


@app.post("/documents/{document_id}/ask")
def ask_document(document_id: int, payload: Question):
    document = get_document(document_id)
    chunks = split_chunks(document["text"])
    selected = relevant_chunks(payload.question, chunks)
    context = "\n\n".join(f"[{i}] {chunk}" for i, chunk in selected)
    answer = ask(
        "Eres un asistente interno. Responde en español usando solo los fragmentos. "
        "Cita cada afirmación con [n]. Si la respuesta no está en los fragmentos, "
        "responde exactamente: No consta en el documento.",
        f"Fragmentos:\n{context}\n\nPregunta: {payload.question}",
    )
    return {
        "document_id": document_id,
        "answer": answer,
        "sources": [{"chunk": i, "text": chunk} for i, chunk in selected],
    }