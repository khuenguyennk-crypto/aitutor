import os

import faiss
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from models import Chunk, Document
from processing import embed, faiss_path
from textutil import tokenize

BRANCH_K = 20
RRF_K = 60

_index_cache = {}


def load_index(document_id: int):
    path = faiss_path(document_id)
    if not os.path.exists(path):
        return None
    mtime = os.path.getmtime(path)
    cached = _index_cache.get(document_id)
    if cached and cached[0] == mtime:
        return cached[1]
    index = faiss.read_index(path)
    _index_cache[document_id] = (mtime, index)
    return index


def label_of(doc: Document, chunk: Chunk) -> dict:
    return {
        "chunk_id": chunk.chunk_id,
        "document_id": doc.document_id,
        "title": doc.title,
        "page": chunk.page,
        "page_end": chunk.page_end,
        "page_label": chunk.page_label or "trang",
        "text": chunk.text,
    }


def hybrid_search(db: Session, docs: list, queries: list, k: int = 8) -> list:
    cleaned = []
    for q in queries:
        stripped = q.strip()
        if stripped and stripped not in cleaned:
            cleaned.append(stripped)
    queries = cleaned
    if not docs or not queries:
        return []
    doc_map = {}
    for d in docs:
        doc_map[d.document_id] = d
    chunks = db.query(Chunk).filter(Chunk.document_id.in_(list(doc_map))).all()
    if not chunks:
        return []
    by_vector = {}
    for c in chunks:
        by_vector[(c.document_id, c.vector_index)] = c

    ranked_lists = []
    similarity = {}

    tokenized = []
    for c in chunks:
        tokenized.append(tokenize(c.text))
    bm25 = BM25Okapi(tokenized)
    for q in queries:
        scores = bm25.get_scores(tokenize(q))
        order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:BRANCH_K]
        ranked = []
        for i in order:
            if scores[i] > 0:
                ranked.append(chunks[i].chunk_id)
        ranked_lists.append(ranked)

    vectors = embed(queries)
    for qv in vectors:
        hits = []
        for doc_id in doc_map:
            index = load_index(doc_id)
            if index is None or index.ntotal == 0:
                continue
            scores, ids = index.search(qv.reshape(1, -1), min(BRANCH_K, index.ntotal))
            for score, vid in zip(scores[0], ids[0]):
                chunk = by_vector.get((doc_id, int(vid)))
                if chunk is not None:
                    hits.append((float(score), chunk.chunk_id))
        hits.sort(reverse=True)
        hits = hits[:BRANCH_K]
        for score, cid in hits:
            similarity[cid] = max(similarity.get(cid, 0.0), score)
        ranked = []
        for _, cid in hits:
            ranked.append(cid)
        ranked_lists.append(ranked)

    fused = {}
    for ranked in ranked_lists:
        for rank, cid in enumerate(ranked):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)

    by_id = {}
    for c in chunks:
        by_id[c.chunk_id] = c
    best = sorted(fused, key=lambda cid: fused[cid], reverse=True)[:k]
    result = []
    for cid in best:
        chunk = by_id[cid]
        item = label_of(doc_map[chunk.document_id], chunk)
        item["score"] = round(fused[cid], 5)
        item["similarity"] = round(similarity.get(cid, 0.0), 4)
        result.append(item)
    return result
