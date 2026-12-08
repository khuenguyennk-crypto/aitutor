import re
import unicodedata

ABBREVIATIONS = {
    "đc": "được", "dc": "được", "k": "không", "ko": "không", "kh": "không", "hok": "không", "khum": "không",
    "gk": "giữa kỳ", "ck": "cuối kỳ", "cmt8": "cách mạng tháng tám", "j": "gì", "ntn": "như thế nào",
    "bn": "bao nhiêu", "bh": "bao giờ", "vs": "với", "tl": "tài liệu", "hk": "học kỳ", "sv": "sinh viên",
    "gv": "giáo viên", "mn": "mọi người", "r": "rồi", "z": "vậy", "v": "vậy", "dk": "được không",
}

CHITCHAT_WORDS = {
    "ok", "oke", "okay", "okie", "cảm", "ơn", "cám", "thanks", "thank", "you", "chào", "hi", "hello",
    "dạ", "vâng", "ừ", "ừm", "uh", "um", "bạn", "nhé", "nha", "ạ", "nhiều", "rồi", "được", "tốt", "hay", "quá",
}

EXAM_A = [r"\bthi\b", r"\bkiểm tra\b"]
EXAM_B = [r"\blịch\b", r"\bngày\b", r"\bgiờ\b", r"\bphòng\b", r"\bkhi nào\b", r"\bbao giờ\b", r"\bmấy giờ\b",
          r"\bở đâu\b", r"\bgiữa kỳ\b", r"\bcuối kỳ\b"]
QUIZ_A = [r"\btạo\b", r"\bcho\b", r"\blàm\b", r"\bra\b", r"\bsoạn\b"]
QUIZ_B = [r"\bquiz\b", r"\btrắc nghiệm\b", r"\bcâu hỏi ôn\b", r"\bbài ôn\b"]
CLAIM_TAIL = r"(đúng không|phải không|đúng hay sai|được không|có đúng không)$"
FOLLOW_UP = r"\b(nó|đó|vậy|còn|ý trên|cái này|cái đó|như trên|kia)\b"


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    kept = []
    for ch in text:
        if unicodedata.category(ch) != "Mn":
            kept.append(ch)
    text = "".join(kept)
    return text.replace("đ", "d").replace("Đ", "D")


def normalize(message: str):
    text = unicodedata.normalize("NFC", message or "").lower()
    text = text.replace("kì", "kỳ")
    words = re.findall(r"\w+|[^\w\s]", text)
    expanded = []
    for w in words:
        expanded.append(ABBREVIATIONS.get(w, w))
    words = expanded
    text = " ".join(words)
    text = re.sub(r"\s+([?.!,;:])", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text, strip_accents(text)


def has_any(patterns: list, text: str, plain: str) -> bool:
    for p in patterns:
        if re.search(p, text) or re.search(strip_accents(p), plain):
            return True
    return False


def exam_type_of(text: str, plain: str):
    if re.search(r"giữa kỳ", text) or "giua ky" in plain:
        return "MIDTERM"
    if re.search(r"cuối kỳ", text) or "cuoi ky" in plain:
        return "FINAL"
    return None


def quiz_info(text: str, plain: str) -> dict:
    num = None
    m = re.search(r"(\d+)\s*câu", text) or re.search(r"(\d+)\s*cau", plain)
    if m:
        num = int(m.group(1))
    scope = None
    m = re.search(r"(chuong|bai)\s*(\d+)", plain)
    if m:
        scope = f"{'chương' if m.group(1) == 'chuong' else 'bài'} {m.group(2)}"
    m2 = re.search(r"trang\s*(\d+)\s*(?:-|–|den|toi)\s*(\d+)", plain)
    if scope is None and m2:
        scope = f"trang {m2.group(1)}-{m2.group(2)}"
    return {"num": num, "scope": scope}


def claims_of(text: str) -> list:
    body = re.sub(r"[?.!\s]+$", "", text)
    body = re.sub(CLAIM_TAIL, "", body).strip(" ,")
    body = re.sub(r"^có phải( là)?\s+", "", body)
    body = re.sub(r"\s+không$", "", body)
    parts = []
    for p in re.split(r"\s+hay\s+", body):
        if p.strip(" ,"):
            parts.append(p.strip(" ,"))
    return parts or [body]


def is_chitchat(text: str) -> bool:
    words = re.findall(r"\w+", text)
    if not 0 < len(words) <= 4:
        return False
    for w in words:
        if w not in CHITCHAT_WORDS:
            return False
    return True


def is_claim(text: str, plain: str) -> bool:
    body = re.sub(r"[?.!\s]+$", "", text)
    plain_body = re.sub(r"[?.!\s]+$", "", plain)
    if re.search(CLAIM_TAIL, body) or re.search(strip_accents(CLAIM_TAIL), plain_body):
        return True
    return (body.startswith("có phải") or plain_body.startswith("co phai")) and plain_body.endswith("khong")


def classify_by_rules(message: str, has_history: bool):
    text, plain = normalize(message)
    if not text:
        return None
    if is_chitchat(text):
        return {"type": "chitchat", "query": text}

    matched = []
    if has_any(EXAM_A, text, plain) and has_any(EXAM_B, text, plain):
        matched.append({"type": "exam", "query": text, "exam_type": exam_type_of(text, plain)})
    if has_any(QUIZ_A, text, plain) and has_any(QUIZ_B, text, plain):
        matched.append({"type": "quiz", "query": text, **quiz_info(text, plain)})
    if is_claim(text, plain):
        matched.append({"type": "claim", "query": text, "claims": claims_of(text)})

    if len(matched) > 1:
        return None
    if len(matched) == 1:
        if matched[0]["type"] != "exam" and has_history and re.search(FOLLOW_UP, text):
            return None
        return matched[0]

    if has_history and re.search(FOLLOW_UP, text):
        return None
    return {"type": "qa", "query": text}


def numbers_in(text: str) -> set:
    return set(re.findall(r"\d+", text or ""))
