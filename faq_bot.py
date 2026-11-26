"""أدوات قراءة والبحث في ملف الأسئلة المحلي لوكيل مركز الشفاء الطبي."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

FALLBACK_MESSAGE = (
    "ما عندي معلومة عن هذا السؤال ضمن معلومات المركز، "
    "تواصل معنا على الرقم 777123456."
)
CONFIDENCE_THRESHOLD = 0.34
ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670]")
STOPWORDS = {"هل", "ما", "متى", "أين", "كم", "من", "في", "على", "إلى", "عن", "يوجد", "توجد", "يمكن", "لي", "لديكم"}


@dataclass(frozen=True)
class FAQ:
    question: str
    answer: str
    category: str


def load_faqs(path: Optional[Path] = None) -> list[FAQ]:
    """تحميل الأسئلة من JSON، دون اتصال خارجي أو نموذج لغوي."""
    path = path or Path(__file__).with_name("faq_data.json")
    raw_items = json.loads(path.read_text(encoding="utf-8"))
    return [FAQ(**item) for item in raw_items]


def normalize_arabic(text: str) -> str:
    """توحيد الاختلافات الإملائية وبعض الصياغات العامية الشائعة."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ى", "ي").replace("ة", "ه")
    text = text.replace("وين", "اين").replace("موقعكم", "موقع المركز")
    text = text.replace("بكم المعاينه", "كم سعر الكشف").replace("بكم المعاينة", "كم سعر الكشف")
    text = text.replace("دوامكم الى متى", "متى يفتح المركز")
    text = text.replace("دوامكم الي متي", "متى يفتح المركز")
    text = text.replace("دوامكم إلى متى", "متى يفتح المركز")
    text = re.sub(r"[ـ،؛؟?!,.\-_/()]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> set[str]:
    return {
        word for word in normalize_arabic(text).split()
        if word not in STOPWORDS and len(word) > 1
    }


def similarity(query: str, candidate: str) -> float:
    query_tokens, candidate_tokens = tokens(query), tokens(candidate)
    if not query_tokens or not candidate_tokens:
        return 0.0
    overlap = len(query_tokens & candidate_tokens) / len(query_tokens | candidate_tokens)
    sequence = SequenceMatcher(None, normalize_arabic(query), normalize_arabic(candidate)).ratio()
    return 0.65 * overlap + 0.35 * sequence


def search_top_faqs(
    query: str,
    faqs: Optional[list[FAQ]] = None,
    top_k: int = 3,
) -> list[dict]:
    """إرجاع أفضل التطابقات من ملف الأسئلة لاستخدامها كأداة للوكيل الذكي."""
    faqs = load_faqs() if faqs is None else faqs
    if not faqs or not isinstance(query, str) or not query.strip():
        return []
    ranked = sorted(
        ((similarity(query, faq.question), faq) for faq in faqs),
        key=lambda item: item[0],
        reverse=True,
    )
    return [
        {
            "question": faq.question,
            "answer": faq.answer,
            "category": faq.category,
            "confidence": round(score, 3),
        }
        for score, faq in ranked[:top_k]
    ]


def list_categories(faqs: Optional[list[FAQ]] = None) -> list[str]:
    """إرجاع قائمة التصنيفات المتاحة في ملف الأسئلة."""
    faqs = load_faqs() if faqs is None else faqs
    return list(dict.fromkeys(faq.category for faq in faqs))


def get_all_faqs(faqs: Optional[list[FAQ]] = None) -> list[dict]:
    """إرجاع جميع الأسئلة والأجوبة من ملف الأسئلة."""
    faqs = load_faqs() if faqs is None else faqs
    return [
        {"question": faq.question, "answer": faq.answer, "category": faq.category}
        for faq in faqs
    ]
