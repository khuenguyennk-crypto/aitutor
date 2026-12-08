import json
import logging
import os
import re
import unicodedata

from openai import OpenAI

import clients
from db import SessionLocal
from http_client import ServiceError
from models import Question, Quiz, QuizClass

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

_openai = None


def openai_client() -> OpenAI:
    global _openai
    if _openai is None:
        _openai = OpenAI()
    return _openai


class GenerateError(Exception):
    pass


logger = logging.getLogger("quiz.generator")


def norm(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub(r"[^\w]+", " ", text)
    return text.strip()


def source_label(chunk: dict) -> str:
    label = chunk.get("page_label") or "trang"
    if chunk["page_end"] != chunk["page"]:
        return f'{chunk["title"]}, {label} {chunk["page"]}–{chunk["page_end"]}'
    return f'{chunk["title"]}, {label} {chunk["page"]}'


GEN_PROMPT = (
    "Bạn soạn câu hỏi trắc nghiệm tiếng Việt CHỈ dựa trên các đoạn tài liệu được cho, không dùng kiến thức ngoài.\n"
    "Mỗi câu hỏi viết trên MỘT dòng, là một đối tượng JSON, không viết gì khác ngoài các dòng JSON:\n"
    '{"chunk_id": <mã đoạn làm căn cứ>, "question": "...", "options": ["A", "B", "C", "D"], "answer": <0-3>, '
    '"evidence": "<một câu ngắn trích NGUYÊN VĂN trong đoạn đó, chứa đáp án đúng>", "explanation": "..."}\n'
    "Luật: đúng 4 lựa chọn khác nhau, đúng 1 đáp án; "
    "evidence phải CHÉP Y NGUYÊN một câu trong đoạn (giữ nguyên từng chữ và dấu tiếng Việt, không tóm tắt, không sửa); "
    "lựa chọn đúng phải là một cụm từ CHÉP Y NGUYÊN từ evidence (được ngắn hơn evidence nhưng không viết lại, không đổi thứ tự từ); "
    "các lựa chọn sai không được xuất hiện trong evidence; không chép lại cả đoạn vào evidence; "
    "các câu hỏi khác nhau, rải đều trên các đoạn.\n"
    "Ví dụ: đoạn có câu \"Chi phí cơ hội là giá trị của phương án tốt nhất bị bỏ qua.\" thì evidence là đúng câu đó "
    "và lựa chọn đúng có thể là \"giá trị của phương án tốt nhất bị bỏ qua\"."
)

SOLVE_PROMPT = (
    "Bạn là người làm bài trắc nghiệm. Với mỗi câu, chọn 1 lựa chọn đúng nhất dựa trên các đoạn tài liệu được cho. "
    'Trả về JSON dạng {"answers": [<chỉ số 0-3 của câu 1>, <câu 2>, ...]}.'
)


def chunks_text(chunks: list) -> str:
    parts = []
    for c in chunks:
        parts.append(f'[chunk_id={c["chunk_id"]}] {c["text"]}')
    return "\n\n".join(parts)


def ai_generate(chunks: list, count: int, items: list):
    messages = [
        {"role": "system", "content": GEN_PROMPT},
        {"role": "user", "content": f"Hãy soạn {count} câu hỏi từ các đoạn sau:\n\n{chunks_text(chunks)}"},
    ]
    stream = openai_client().chat.completions.create(model=MODEL, messages=messages, temperature=0.4, stream=True)
    buffer = ""

    def take_line(line: str) -> bool:
        line = line.strip().strip(",")
        if not line.startswith("{"):
            return False
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            return False
        return True

    for part in stream:
        if not part.choices:
            continue
        buffer += part.choices[0].delta.content or ""
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            if take_line(line):
                yield len(items)
    if take_line(buffer):
        yield len(items)


def check_sources(items: list, chunk_map: dict) -> list:
    good = []
    rejected = {"sai_dinh_dang": 0, "ma_doan_sai": 0, "khong_du_4_lua_chon": 0,
                "bang_chung_khong_co_trong_doan": 0, "dap_an_khong_co_trong_bang_chung": 0,
                "lua_chon_sai_nam_trong_bang_chung": 0}
    for it in items:
        try:
            cid = int(it.get("chunk_id"))
            options = []
            for o in it.get("options", []):
                options.append(str(o).strip())
            answer = int(it.get("answer"))
        except (TypeError, ValueError):
            rejected["sai_dinh_dang"] += 1
            continue
        chunk = chunk_map.get(cid)
        evidence = str(it.get("evidence", "")).strip()
        if chunk is None or not evidence or not it.get("question"):
            rejected["ma_doan_sai"] += 1
            continue
        distinct = set()
        for o in options:
            distinct.add(norm(o))
        if len(options) != 4 or len(distinct) != 4 or not 0 <= answer < 4:
            rejected["khong_du_4_lua_chon"] += 1
            continue
        ev = norm(evidence)
        if ev not in norm(chunk["text"]):
            rejected["bang_chung_khong_co_trong_doan"] += 1
            continue
        if norm(options[answer]) not in ev:
            rejected["dap_an_khong_co_trong_bang_chung"] += 1
            continue
        wrong_in_evidence = False
        for i, o in enumerate(options):
            if i != answer and norm(o) in ev:
                wrong_in_evidence = True
                break
        if wrong_in_evidence:
            rejected["lua_chon_sai_nam_trong_bang_chung"] += 1
            continue
        good.append({
            "text": str(it["question"]).strip(),
            "options": options,
            "answer": answer,
            "explanation": str(it.get("explanation", "")).strip(),
            "source_chunk_id": cid,
            "source_label": source_label(chunk),
            "source_text": chunk["text"],
            "evidence_text": evidence,
        })
    logger.info("Kiểm tra nguồn: %d/%d câu đạt; câu bị loại: %s", len(good), len(items), rejected)
    return good


def ai_resolve(questions: list, chunks: list) -> list:
    if not questions:
        return []
    blocks = []
    for i, q in enumerate(questions):
        option_lines = []
        for j, o in enumerate(q["options"]):
            option_lines.append(f"  {j}. {o}")
        blocks.append(f"Câu {i + 1}: {q['text']}\n" + "\n".join(option_lines))
    listing = "\n".join(blocks)
    response = openai_client().chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SOLVE_PROMPT},
            {"role": "user", "content": f"Tài liệu:\n{chunks_text(chunks)}\n\nCác câu hỏi:\n{listing}"},
        ],
    )
    try:
        answers = json.loads(response.choices[0].message.content).get("answers", [])
    except (json.JSONDecodeError, AttributeError):
        return []
    kept = []
    for i, q in enumerate(questions):
        if i < len(answers) and str(answers[i]) == str(q["answer"]):
            kept.append(q)
    logger.info("AI giải lại: giữ %d/%d câu", len(kept), len(questions))
    return kept


def load_chunks(course_id: int, class_ids: list, scope: str, match: str) -> list:
    try:
        data = clients.chunks_by_scope(course_id, class_ids, scope, match)
        if data["document_count"] == 0:
            raise GenerateError("Môn này chưa có tài liệu đã xử lý để tạo quiz")
        chunks = data["chunks"]
        if not chunks:
            chunks = clients.search_scope(course_id, class_ids, scope, match)["results"]
    except ServiceError:
        raise GenerateError("Không lấy được tài liệu, vui lòng thử lại sau")
    if not chunks:
        raise GenerateError("Không tìm thấy nội dung cho phạm vi này, hãy thử đổi phạm vi")
    return chunks


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def run_generation(job: dict):
    total = job["num"]
    try:
        yield sse("status", {"step": "Đang lấy nội dung tài liệu…"})
        chunks = load_chunks(job["course_id"], job["source_class_ids"], job["scope"], job["match"])
        chunk_map = {}
        for c in chunks:
            chunk_map[c["chunk_id"]] = c

        items = []
        for n in ai_generate(chunks, total, items):
            n = min(n, total)
            yield sse("status", {"step": f"Đang tạo quiz… {n}/{total}", "done": n, "total": total})
        yield sse("status", {"step": "Đang kiểm tra nguồn…", "done": min(len(items), total), "total": total})
        accepted = ai_resolve(check_sources(items, chunk_map), chunks)[:total]

        missing = total - len(accepted)
        if missing > 0:
            yield sse("status", {"step": f"Đang sinh bù {missing} câu…", "done": len(accepted), "total": total})
            extra = []
            for _ in ai_generate(chunks, missing, extra):
                pass
            more = ai_resolve(check_sources(extra, chunk_map), chunks)
            seen = set()
            for q in accepted:
                seen.add(norm(q["text"]))
            for q in more:
                if len(accepted) < total and norm(q["text"]) not in seen:
                    accepted.append(q)
                    seen.add(norm(q["text"]))

        if not accepted:
            raise GenerateError("Không tạo được câu hỏi nào đạt kiểm tra nguồn, hãy thử đổi phạm vi")

        quiz_id = save_quiz(job, accepted)
        yield sse("done", {"quiz_id": quiz_id, "title": job["title"], "num_questions": len(accepted), "requested": total})
    except GenerateError as exc:
        yield sse("error", {"message": str(exc)})
    except Exception:
        yield sse("error", {"message": "Lỗi khi tạo quiz, vui lòng thử lại sau"})


def save_quiz(job: dict, questions: list) -> int:
    db = SessionLocal()
    try:
        quiz = Quiz(
            course_id=job["course_id"],
            kind=job["kind"],
            owner_id=job.get("owner_id"),
            created_by_id=job.get("created_by_id"),
            created_by_name=job.get("created_by_name"),
            title=job["title"],
            scope=job["scope"],
            is_public=False,
        )
        db.add(quiz)
        db.flush()
        for i, q in enumerate(questions):
            db.add(Question(quiz_id=quiz.quiz_id, order_index=i, text=q["text"],
                            options=json.dumps(q["options"], ensure_ascii=False), answer=q["answer"],
                            explanation=q["explanation"], source_chunk_id=q["source_chunk_id"],
                            source_label=q["source_label"], source_text=q["source_text"],
                            evidence_text=q["evidence_text"]))
        for cid in job.get("link_class_ids", []):
            db.add(QuizClass(quiz_id=quiz.quiz_id, class_id=cid))
        db.commit()
        return quiz.quiz_id
    finally:
        db.close()
