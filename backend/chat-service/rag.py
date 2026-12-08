import os
import re
import unicodedata

import ai
import clients
from nlp import strip_accents

MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.3"))
NOT_FOUND = "Tôi không tìm thấy thông tin này trong tài liệu của môn học."
NO_DOCUMENT = "Môn này chưa có tài liệu đã xử lý để tra cứu. Bạn hãy thử lại sau khi giáo trình được đưa lên."

CITE = re.compile(r"\[(\d+)\]")
BULLET = re.compile(r"^\s*([-•*]|\d+[.)])\s+")
PAGE = re.compile(r"\btrang\s*(\d+)(?:\s*(?:-|–|den|toi)\s*(\d+))?")


def page_scope(text: str):
    if not text:
        return None
    match = PAGE.search(strip_accents(text).lower())
    if not match:
        return None
    first_page = match.group(1)
    last_page = match.group(2)
    if last_page:
        return f"trang {first_page}-{last_page}"
    return f"trang {first_page}"


def split_units(text: str) -> list:
    units = []
    if not text:
        return units
    lines = text.split("\n")
    for line_number, line in enumerate(lines):
        marker = ""
        body = line
        bullet = BULLET.match(line)
        if bullet:
            symbol = bullet.group(1)
            if symbol in ("-", "•", "*"):
                marker = "- "
            else:
                marker = symbol + " "
            body = line[bullet.end():]
        for part in re.split(r"(?<=[.!?…])\s+", body):
            sentence = part.strip()
            if sentence:
                units.append({"text": sentence, "line": line_number, "marker": marker})
    return units


def join_units(units: list) -> str:
    lines = []
    for unit in units:
        same_line_as_previous = len(lines) > 0 and lines[-1]["line"] == unit["line"]
        if same_line_as_previous:
            lines[-1]["texts"].append(unit["text"])
        else:
            lines.append({"line": unit["line"], "marker": unit["marker"], "texts": [unit["text"]]})
    result_lines = []
    for line in lines:
        result_lines.append(line["marker"] + " ".join(line["texts"]))
    return "\n".join(result_lines)


def refs_of(sentence: str, count: int):
    refs = []
    for n in CITE.findall(sentence):
        refs.append(int(n))
    bad = False
    valid = set()
    for n in refs:
        if 1 <= n <= count:
            valid.add(n)
        else:
            bad = True
    return sorted(valid), bad


def proper_names(text: str) -> list:
    words = re.findall(r"\w+", text)
    names = []
    for i, w in enumerate(words):
        if i > 0 and len(w) > 1 and w[0].isupper():
            names.append(w)
    return names


def code_check(sentence: str, refs: list, chunks: list) -> bool:
    if not refs:
        return False
    texts = []
    for n in refs:
        texts.append(chunks[n - 1]["text"])
    source = unicodedata.normalize("NFC", " ".join(texts)).lower()
    clean = unicodedata.normalize("NFC", re.sub(r"^\d+[.)]\s+", "", CITE.sub("", sentence)))
    for number in re.findall(r"\d+", clean):
        if number not in source:
            return False
    for name in proper_names(clean):
        if name.lower() not in source:
            return False
    return True


def verify_text(text: str, chunks: list):
    units = split_units(text)
    sentences = []
    for u in units:
        sentences.append(u["text"])
    details, candidates = [], []
    for i, s in enumerate(sentences):
        refs, bad = refs_of(s, len(chunks))
        ok = not bad and code_check(s, refs, chunks)
        details.append({"sentence": s, "refs": refs, "code_ok": ok})
        if ok:
            candidates.append(i)
    to_judge = []
    for i in candidates:
        to_judge.append((CITE.sub("", sentences[i]).strip(), details[i]["refs"]))
    judged = ai.judge(to_judge, chunks)
    kept = []
    for j, i in enumerate(candidates):
        supported = judged.get(j, False)
        details[i]["ai_ok"] = supported
        if supported:
            kept.append(units[i])
    score = len(kept) / len(sentences) if sentences else 0.0
    return join_units(kept), score, details


def cite_sources(text: str, chunks: list):
    old_numbers = []
    for number_text in CITE.findall(text):
        number = int(number_text)
        if 1 <= number <= len(chunks) and number not in old_numbers:
            old_numbers.append(number)

    renumbered = text
    sources = []
    for index, old in enumerate(old_numbers):
        new = index + 1
        renumbered = renumbered.replace(f"[{old}]", f"[#{new}]")
        chunk = chunks[old - 1]
        sources.append({"n": new, "document_id": chunk["document_id"], "title": chunk["title"],
                        "page": chunk["page"], "page_end": chunk["page_end"], "page_label": chunk["page_label"]})
    renumbered = renumbered.replace("[#", "[")
    return renumbered, sources


def looks_not_found(text: str) -> bool:
    return not CITE.search(text) and "không tìm thấy" in text.lower()


def answer_question(question: str, chunks: list, history: list):
    attempts = []
    for strict in (False, True):
        if strict:
            yield "status", "Đang soạn lại câu trả lời…"
        text = ai.answer(question, chunks, history, strict=strict)
        if looks_not_found(text):
            yield "result", (NOT_FOUND, [], {"score": 0, "reason": "AI không tìm thấy trong tài liệu"})
            return
        yield "status", "Đang kiểm tra với tài liệu…"
        kept, score, details = verify_text(text, chunks)
        attempts.append({"score": round(score, 2), "details": details})
        if kept and score >= 0.5:
            final, sources = cite_sources(kept, chunks)
            yield "result", (final, sources, {"score": round(score, 2), "attempts": attempts})
            return
    yield "result", (NOT_FOUND, [], {"score": 0, "attempts": attempts})


VERDICT_TEXT = {"DUNG": "Đúng.", "SAI": "Không đúng.", "KHONG_DE_CAP": "Tài liệu không đề cập."}


def answer_claims(question: str, claims: list, chunks: list):
    results, log = None, []
    for strict in (False, True):
        if strict:
            yield "status", "Đang soạn lại câu trả lời…"
        verdicts = ai.check_claims(question, claims, chunks, strict=strict)
        yield "status", "Đang kiểm tra với tài liệu…"
        results, need_retry = [], False
        for i, claim in enumerate(claims):
            v = verdicts[i] if i < len(verdicts) and isinstance(verdicts[i], dict) else {}
            verdict = str(v.get("verdict", "KHONG_DE_CAP")).upper()
            if verdict not in VERDICT_TEXT:
                verdict = "KHONG_DE_CAP"
            info = str(v.get("info") or "")
            if verdict == "KHONG_DE_CAP":
                kept, score, details = "", 0.0, []
            else:
                kept, score, details = verify_text(info, chunks)
            info_ok = kept.replace("\n", " ")
            if verdict == "DUNG":
                ref_set = set()
                for n in CITE.findall(info_ok):
                    ref_set.add(int(n))
                refs = sorted(ref_set)
                if not info_ok or not code_check(claim + " [x]", refs, chunks):
                    need_retry = True
                    verdict = "KHONG_DE_CAP"
            elif verdict == "SAI" and not info_ok:
                verdict = "KHONG_DE_CAP"
            results.append({"claim": claim, "verdict": verdict, "info": info_ok if verdict != "KHONG_DE_CAP" else ""})
            log.append({"claim": claim, "verdict": verdict, "details": details})
        if not need_retry:
            break

    lines = []
    for r in results:
        text = VERDICT_TEXT[r["verdict"]]
        if r["info"]:
            text += f" Theo tài liệu: {r['info']}"
        lines.append(f"- Nhận định \"{r['claim']}\": {text}" if len(results) > 1 else text)
    content = "\n".join(lines)
    supported = 0
    for r in results:
        if r["verdict"] != "KHONG_DE_CAP":
            supported += 1
    verification = {"score": round(supported / len(results), 2) if results else 0, "claims": log}
    content, sources = cite_sources(content, chunks)
    yield "result", (content, sources, verification)


def run(course_id: int, class_ids: list, kind: str, query: str, original: str, claims: list, history: list):
    pages = page_scope(original)
    if pages is None:
        pages = page_scope(query)
    if pages:
        yield "status", f"Đang lấy nội dung {pages}…"
        data = clients.chunks_by_page(course_id, class_ids, pages)
        if data["document_count"] == 0:
            yield "answer", {"content": NO_DOCUMENT, "sources": [], "verification": {"reason": "no_document"}}
            return
        chunks = data["chunks"]
        if not chunks:
            content = f"Tôi không tìm thấy {pages} trong tài liệu của môn học."
            yield "answer", {"content": content, "sources": [], "verification": {"reason": "page_not_found", "pages": pages}}
            return
        best = 1.0
    else:
        yield "status", "Đang tìm trong tài liệu…"
        data = clients.search(course_id, class_ids, query, original)
        if data["document_count"] == 0:
            yield "answer", {"content": NO_DOCUMENT, "sources": [], "verification": {"reason": "no_document"}}
            return
        chunks = data["results"]

        best = 0.0
        if chunks:
            best = chunks[0]["similarity"]
            for chunk in chunks:
                if chunk["similarity"] > best:
                    best = chunk["similarity"]
        if not chunks or best < MIN_SIMILARITY:
            yield "answer", {"content": NOT_FOUND, "sources": [], "verification": {"reason": "gate", "best_similarity": best}}
            return

    yield "status", "Đang soạn câu trả lời…"
    flow = answer_claims(query, claims, chunks) if kind == "claim" else answer_question(query, chunks, history)
    content, sources, verification = NOT_FOUND, [], {}
    for event, value in flow:
        if event == "status":
            yield "status", value
        else:
            content, sources, verification = value
    verification["best_similarity"] = best
    yield "answer", {"content": content, "sources": sources, "verification": verification}
