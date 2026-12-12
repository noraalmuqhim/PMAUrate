"""نسخة بايثون من lib/filter.js (للتعليم على التعليقات القديمة فقط)."""

import os
import re

_JS = os.path.join(os.path.dirname(__file__), "..", "lib", "filter.js")
_src = open(_JS, encoding="utf-8").read()
BAD_WORDS = re.findall(r"'([^']+)'", re.search(r"BAD_WORDS = \[(.*?)\];", _src, re.S).group(1))


def normalize(t):
    t = str(t or "").lower()
    t = re.sub(r"[ً-ْـ]", "", t)
    t = re.sub(r"[أإآ]", "ا", t).replace("ة", "ه").replace("ى", "ي")
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return re.sub(r"(.)\1{2,}", r"\1", t)


BAD = {normalize(w) for w in BAD_WORDS}
PREFIXES = ["وال", "بال", "فال", "لل", "ال", "يا", "و", "ف", "ب"]


def check_text(text):
    toks = [t for t in re.split(r"[^a-zء-ي]+", normalize(text)) if t]
    for t in toks:
        if t in BAD or any(t.startswith(p) and t[len(p):] in BAD for p in PREFIXES):
            return "bad"
    t = normalize(text)
    if (re.search(r"\d[\d\s-]{6,}\d", t) or re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", t)
            or re.search(r"(^|\s)@\w{3,}", t) or re.search(r"(https?://|www\.|t\.me|wa\.me)", t)
            or re.search(r"(سناب|واتس|تيليجرام|تلقرام|تليقرام|انستا)", t)):
        return "contact"
    return None
