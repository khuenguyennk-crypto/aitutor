import json
import logging
import os
from datetime import datetime

from openai import OpenAI

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
logger = logging.getLogger("chat.ai")

_openai = None


def client() -> OpenAI:
    global _openai
    if _openai is None:
        _openai = OpenAI()
    return _openai


def ask_json(system: str, user: str, temperature: float = 0) -> dict:
    response = client().chat.completions.create(
        model=MODEL,
        temperature=temperature,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    try:
        return json.loads(response.choices[0].message.content)
    except (json.JSONDecodeError, TypeError):
        return {}


def history_text(history: list) -> str:
    lines = []
    for m in history:
        who = "SV" if m["role"] == "user" else "Trợ lý"
        lines.append(f"{who}: {m['content']}")
    return "\n".join(lines)


CLASSIFY_PROMPT = (
    "Bạn phân loại tin nhắn của sinh viên gửi cho chatbot môn học. Hiểu theo ý nghĩa, không dựa vào dấu chấm hỏi. "
    "Dùng lịch sử chat để hiểu các từ như 'nó', 'đó', 'vậy', 'còn'. Không trả lời câu hỏi. "
    "Trả JSON: {\"type\": \"qa\" | \"claim\" | \"chitchat\" | \"exam\" | \"quiz\", "
    "\"query\": \"câu dùng để tìm: đầy đủ, mở rộng viết tắt, nối ngữ cảnh\", "
    "\"claims\": [\"các nhận định của SV, giữ nguyên mọi con số\"], "
    "\"exam_type\": \"MIDTERM\" | \"FINAL\" | null, \"num\": số câu hoặc null, \"scope\": \"phạm vi\" hoặc null, "
    "\"reply\": \"câu đáp ngắn nếu là chitchat\"}. "
    "qa = hỏi kiến thức; claim = hỏi một nhận định đúng hay sai, hoặc hỏi lựa chọn A hay B; "
    "exam = hỏi lịch thi; quiz = yêu cầu tạo câu hỏi ôn tập / trắc nghiệm; chitchat = chào hỏi, cảm ơn."
)


def classify(message: str, history: list) -> dict:
    user = (
        f"Ngày giờ hiện tại: {datetime.now():%d/%m/%Y %H:%M}\n"
        f"Lịch sử chat:\n{history_text(history) or '(trống)'}\n\n"
        f"Tin nhắn mới: {message}"
    )
    data = ask_json(CLASSIFY_PROMPT, user)
    logger.info("AI phân loại: %r → %s", message, data.get("type"))
    return data


ANSWER_PROMPT = (
    "Bạn là trợ lý học tập. Chỉ trả lời dựa trên các đoạn tài liệu được đánh số [1], [2]…, không dùng kiến thức ngoài. "
    "Sau MỖI câu phải ghi số nguồn dạng [n] của đoạn chứa thông tin đó. "
    "Giữ đúng năm, số liệu, tên riêng như trong đoạn. Không có thông tin trong tài liệu thì nói rõ là không tìm thấy. "
    "Trả lời bằng tiếng Việt, ngắn gọn. "
    "Khi sinh viên yêu cầu liệt kê / gạch đầu dòng, hoặc câu trả lời gồm nhiều ý ngang hàng, "
    "viết mỗi ý trên một dòng riêng bắt đầu bằng \"- \", mỗi dòng là một câu và kết thúc bằng số nguồn [n]. "
    "Các trường hợp khác viết thành đoạn văn."
)

CLAIM_PROMPT = (
    "Bạn kiểm tra nhận định của sinh viên CHỈ dựa trên các đoạn tài liệu được đánh số [1], [2]…. "
    "Với mỗi nhận định, kết luận: \"DUNG\" (tài liệu nói đúng như vậy, mọi chi tiết đều có trong tài liệu), "
    "\"SAI\" (tài liệu nói khác), hoặc \"KHONG_DE_CAP\" (tài liệu không nói tới; khi đó KHÔNG được kết luận SAI). "
    "Trả JSON: {\"verdicts\": [{\"claim\": \"...\", \"verdict\": \"DUNG\" | \"SAI\" | \"KHONG_DE_CAP\", "
    "\"info\": \"Thông tin đúng theo tài liệu, mỗi câu kết thúc bằng số nguồn [n]; để trống nếu KHONG_DE_CAP\"}]}"
)


def sources_text(chunks: list) -> str:
    parts = []
    for i, c in enumerate(chunks):
        parts.append(f"[{i + 1}] (Tài liệu \"{c['title']}\", {c['page_label']} {c['page']})\n{c['text']}")
    return "\n\n".join(parts)


def answer(question: str, chunks: list, history: list, strict: bool = False) -> str:
    extra = "\nLần trước có câu không có căn cứ: chỉ viết những câu có trong đoạn, ghi đúng số nguồn." if strict else ""
    response = client().chat.completions.create(
        model=MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": ANSWER_PROMPT + extra},
            {"role": "user", "content": f"Lịch sử chat:\n{history_text(history) or '(trống)'}\n\n"
                                        f"Tài liệu:\n{sources_text(chunks)}\n\nCâu hỏi: {question}"},
        ],
    )
    return response.choices[0].message.content or ""


def check_claims(question: str, claims: list, chunks: list, strict: bool = False) -> list:
    extra = " Lần trước có kết luận không có căn cứ: chỉ kết luận DUNG khi mọi chi tiết của nhận định đều có trong đoạn." if strict else ""
    lines = []
    for c in claims:
        lines.append(f"- {c}")
    listing = "\n".join(lines)
    data = ask_json(CLAIM_PROMPT + extra, f"Tài liệu:\n{sources_text(chunks)}\n\nCâu hỏi gốc: {question}\nCác nhận định:\n{listing}")
    return data.get("verdicts", []) if isinstance(data.get("verdicts"), list) else []


JUDGE_PROMPT = (
    "Bạn đối chiếu ý nghĩa: với mỗi câu, xem các đoạn nguồn được dẫn có nói đúng nội dung câu đó không. "
    "Trả JSON: {\"results\": [{\"i\": <số thứ tự câu>, \"supported\": true | false}]}"
)


def judge(sentences: list, chunks: list) -> dict:
    if not sentences:
        return {}
    parts = []
    for i, (text, refs) in enumerate(sentences):
        cited_lines = []
        for n in refs:
            cited_lines.append(f"[{n}] {chunks[n - 1]['text']}")
        cited = "\n".join(cited_lines)
        parts.append(f"Câu {i}: {text}\nĐoạn nguồn:\n{cited}")
    data = ask_json(JUDGE_PROMPT, "\n\n".join(parts))
    result = {}
    for r in data.get("results", []):
        try:
            result[int(r["i"])] = bool(r["supported"])
        except (KeyError, TypeError, ValueError):
            continue
    return result
