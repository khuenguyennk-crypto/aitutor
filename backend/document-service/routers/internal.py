import re

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db import get_db
from models import Chunk, Document, DocumentClass
from processing import remove_files
from search import hybrid_search, label_of
from security import verify_internal_key
from textutil import unaccent

router = APIRouter(prefix="/internal", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])


class SearchIn(BaseModel):
    course_id: int
    class_ids: list[int] = []
    query: str
    original: str = ""
    k: int = 8


def parse_ids(text: str) -> list:
    ids = []
    for x in (text or "").split(","):
        if x.strip().isdigit():
            ids.append(int(x))
    return ids


def source_documents(db: Session, course_id: int, class_ids: list, match: str = "any", only_completed: bool = True) -> list:
    q = db.query(Document).filter(Document.course_id == course_id)
    if only_completed:
        q = q.filter(Document.status == "COMPLETED")
    docs = q.all()
    links = {}
    doc_ids = []
    for d in docs:
        doc_ids.append(d.document_id)
    for r in db.query(DocumentClass).filter(DocumentClass.document_id.in_(doc_ids or [0])).all():
        links.setdefault(r.document_id, set()).add(r.class_id)
    wanted = set(class_ids)
    result = []
    for d in docs:
        if d.scope == "CORE":
            result.append(d)
        elif d.is_public and wanted:
            linked = links.get(d.document_id, set())
            if (match == "all" and wanted <= linked) or (match != "all" and wanted & linked):
                result.append(d)
    return result


@router.get("/documents")
def internal_documents(course_id: int, class_ids: str = Query(default=""), db: Session = Depends(get_db)):
    docs = source_documents(db, course_id, parse_ids(class_ids), only_completed=False)
    result = []
    for d in docs:
        result.append({"document_id": d.document_id, "title": d.title, "scope": d.scope, "status": d.status})
    return result


@router.post("/search")
def internal_search(body: SearchIn, db: Session = Depends(get_db)):
    docs = source_documents(db, body.course_id, body.class_ids)
    results = hybrid_search(db, docs, [body.query, body.original], k=body.k)
    return {"document_count": len(docs), "results": results}


def spread(items: list, limit: int) -> list:
    if len(items) <= limit:
        return items
    step = len(items) / limit
    picked = []
    for i in range(limit):
        picked.append(items[int(i * step)])
    return picked


def chunks_by_scope(db: Session, docs: list, scope: str) -> list:
    scope_n = unaccent(scope).strip()
    if not scope_n:
        return []
    ordered = {}
    for d in docs:
        ordered[d.document_id] = db.query(Chunk).filter_by(document_id=d.document_id).order_by(Chunk.vector_index).all()

    by_title = []
    for d in docs:
        if scope_n in unaccent(d.title):
            for c in ordered[d.document_id]:
                by_title.append((d, c))
    if by_title:
        return by_title

    found = []
    m = re.search(r"(chuong|bai)\s+(\d+)", scope_n)
    if m:
        word, number = m.group(1), int(m.group(2))
        start_re = re.compile(rf"\b{word}\s+{number}\b")
        stop_re = re.compile(rf"\b{word}\s+{number + 1}\b")
        for d in docs:
            inside = False
            for c in ordered[d.document_id]:
                text = unaccent(c.text)
                if not inside and start_re.search(text):
                    inside = True
                elif inside and stop_re.search(text):
                    break
                if inside:
                    found.append((d, c))
        return found

    m = re.search(r"trang\s+(\d+)\s*(?:-|–|den|toi)?\s*(\d+)?", scope_n)
    if m:
        first = int(m.group(1))
        last = int(m.group(2) or first)
        for d in docs:
            for c in ordered[d.document_id]:
                if c.page <= last and c.page_end >= first:
                    found.append((d, c))
    return found


@router.get("/chunks")
def internal_chunks(
    ids: str = Query(default=""),
    course_id: int = Query(default=None),
    class_ids: str = Query(default=""),
    scope: str = Query(default=""),
    match: str = Query(default="any"),
    limit: int = Query(default=15),
    db: Session = Depends(get_db),
):
    if ids:
        id_list = parse_ids(ids)
        rows = db.query(Chunk, Document).join(Document, Document.document_id == Chunk.document_id).filter(Chunk.chunk_id.in_(id_list)).all()
        result = []
        for c, d in rows:
            result.append(label_of(d, c))
        return result

    docs = source_documents(db, course_id, parse_ids(class_ids), match=match)
    pairs = chunks_by_scope(db, docs, scope)
    chunks = []
    for d, c in spread(pairs, limit):
        chunks.append(label_of(d, c))
    return {"document_count": len(docs), "chunks": chunks}


@router.post("/search-scope")
def internal_search_scope(body: SearchIn, match: str = Query(default="any"), db: Session = Depends(get_db)):
    docs = source_documents(db, body.course_id, body.class_ids, match=match)
    return {"document_count": len(docs), "results": hybrid_search(db, docs, [body.query], k=body.k)}


def delete_doc(db: Session, doc: Document):
    remove_files(doc)
    db.delete(doc)


@router.delete("/documents", status_code=204)
def internal_delete(
    course_id: int = Query(default=None),
    class_id: int = Query(default=None),
    creator_id: int = Query(default=None),
    db: Session = Depends(get_db),
):
    if course_id is not None:
        for doc in db.query(Document).filter_by(course_id=course_id).all():
            delete_doc(db, doc)
    if class_id is not None:
        doc_ids = []
        for r in db.query(DocumentClass).filter_by(class_id=class_id).all():
            doc_ids.append(r.document_id)
        db.query(DocumentClass).filter_by(class_id=class_id).delete()
        db.flush()
        for doc_id in doc_ids:
            doc = db.get(Document, doc_id)
            if doc is None or db.query(DocumentClass).filter_by(document_id=doc_id).count() > 0:
                continue
            doc.is_public = False
            if doc.created_by_id is None:
                delete_doc(db, doc)
    if creator_id is not None:
        for doc in db.query(Document).filter_by(created_by_id=creator_id).all():
            if db.query(DocumentClass).filter_by(document_id=doc.document_id).count() == 0:
                delete_doc(db, doc)
            else:
                doc.created_by_id = None
    db.commit()
    return Response(status_code=204)
