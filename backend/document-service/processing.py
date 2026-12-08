import os
import shutil
import unicodedata
from datetime import datetime

import faiss
import numpy as np
from docx import Document as DocxDocument
from openai import OpenAI
from pypdf import PdfReader

from db import SessionLocal
from models import Chunk, Document

EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
FAISS_DIR = "faiss_docs"
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
PART_SIZE = 3000
ALLOWED_TYPES = ("pdf", "docx", "txt")

_openai = None


def openai_client() -> OpenAI:
    global _openai
    if _openai is None:
        _openai = OpenAI()
    return _openai


class ProcessError(Exception):
    pass


def split_parts(text: str) -> list:
    text = text.strip()
    parts = []
    while text:
        if len(text) <= PART_SIZE:
            parts.append(text)
            break
        cut = text.rfind("\n", 0, PART_SIZE)
        if cut < PART_SIZE // 2:
            cut = PART_SIZE
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return parts


def extract_pages(path: str, file_type: str):
    if file_type == "pdf":
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise ProcessError("PDF có mật khẩu")
            except Exception:
                raise ProcessError("PDF có mật khẩu")
        pages = []
        total = 0
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            pages.append(text)
            total += len(text)
        if total < 20:
            raise ProcessError("PDF không có chữ (có thể là PDF scan)")
        return pages, "trang"

    if file_type == "docx":
        doc = DocxDocument(path)
        pages, current = [], []
        for para in doc.paragraphs:
            xml = para._element.xml
            if ('w:type="page"' in xml or "lastRenderedPageBreak" in xml) and current:
                pages.append("\n".join(current))
                current = []
            if para.text.strip():
                current.append(para.text)
        if current:
            pages.append("\n".join(current))
        if len(pages) > 1:
            return pages, "trang"
        return split_parts("\n".join(pages)), "phần"

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return split_parts(f.read()), "phần"


def make_chunks(pages: list) -> list:
    full, starts = "", []
    for number, text in enumerate(pages, start=1):
        if not text.strip():
            continue
        starts.append((len(full), number))
        full += unicodedata.normalize("NFC", text.strip()) + "\n"

    def page_at(offset: int) -> int:
        page = starts[0][1]
        for start, number in starts:
            if start <= offset:
                page = number
        return page

    chunks, start = [], 0
    while start < len(full):
        end = min(start + CHUNK_SIZE, len(full))
        text = full[start:end].strip()
        if text:
            chunks.append({"page": page_at(start), "page_end": page_at(end - 1), "text": text})
        if end >= len(full):
            break
        start = end - CHUNK_OVERLAP
    return chunks


def embed(texts: list) -> np.ndarray:
    response = openai_client().embeddings.create(model=EMBED_MODEL, input=texts)
    rows = []
    for item in response.data:
        rows.append(item.embedding)
    vectors = np.array(rows, dtype="float32")
    faiss.normalize_L2(vectors)
    return vectors


def faiss_path(document_id: int) -> str:
    return os.path.join(FAISS_DIR, f"doc_{document_id}", "index.faiss")


def remove_files(doc: Document):
    if doc.file_path and os.path.exists(doc.file_path):
        os.remove(doc.file_path)
    shutil.rmtree(os.path.join(FAISS_DIR, f"doc_{doc.document_id}"), ignore_errors=True)


def set_progress(db, doc: Document, progress: int):
    doc.progress = progress
    doc.progress_updated_at = datetime.now()
    db.commit()


def process_document(document_id: int):
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        try:
            doc.status = "PROCESSING"
            doc.error_message = None
            set_progress(db, doc, 5)

            db.query(Chunk).filter_by(document_id=document_id).delete()
            shutil.rmtree(os.path.join(FAISS_DIR, f"doc_{document_id}"), ignore_errors=True)
            db.commit()

            pages, label = extract_pages(doc.file_path, doc.file_type)
            chunks = make_chunks(pages)
            if not chunks:
                raise ProcessError("File rỗng, không có chữ")
            set_progress(db, doc, 20)

            vectors = []
            batch = 100
            for i in range(0, len(chunks), batch):
                try:
                    texts = []
                    for chunk in chunks[i:i + batch]:
                        texts.append(chunk["text"])
                    vectors.append(embed(texts))
                except Exception as exc:
                    raise ProcessError(f"Lỗi khi gọi OpenAI tạo vector: {exc}")
                set_progress(db, doc, 20 + int(70 * min(i + batch, len(chunks)) / len(chunks)))

            matrix = np.vstack(vectors)
            index = faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            os.makedirs(os.path.dirname(faiss_path(document_id)), exist_ok=True)
            faiss.write_index(index, faiss_path(document_id))

            for position, c in enumerate(chunks):
                db.add(Chunk(document_id=document_id, page=c["page"], page_end=c["page_end"], page_label=label,
                             text=c["text"], vector_index=position))
            doc.chunk_count = len(chunks)
            doc.status = "COMPLETED"
            set_progress(db, doc, 100)
        except Exception as exc:
            db.rollback()
            doc = db.get(Document, document_id)
            message = str(exc) if isinstance(exc, ProcessError) else f"Không đọc được file: {exc}"
            doc.status = "FAILED"
            doc.error_message = message
            doc.progress_updated_at = datetime.now()
            db.commit()
    finally:
        db.close()
