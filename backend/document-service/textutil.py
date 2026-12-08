import re
import unicodedata


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", (text or "").lower())


def unaccent(text: str) -> str:
    text = unicodedata.normalize("NFD", normalize(text))
    kept = []
    for ch in text:
        if unicodedata.category(ch) != "Mn":
            kept.append(ch)
    text = "".join(kept)
    return text.replace("đ", "d")


def tokenize(text: str) -> list:
    return re.findall(r"\w+", normalize(text))
