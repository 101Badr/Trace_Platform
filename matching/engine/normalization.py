"""
Text normalization for Arabic and English report text.

Documented policy (docs/BUSINESS_RULES.md §2.6):
1. Unicode NFKC, then lower-case (English case folding with str.casefold()).
2. Remove Arabic diacritics (tashkeel) and tatweel "ـ".
3. Unify Alef forms  أ إ آ ٱ → ا
   Unify Yaa/Alef-maqsura  ى → ي
   Unify Taa-marbuta  ة → ه
   Unify hamza seats  ؤ → و , ئ → ي
4. Convert Arabic-Indic digits ٠-٩ / ۰-۹ to 0-9.
5. Replace punctuation with spaces and collapse whitespace.
6. Tokenize on whitespace, drop stop-words and 1-letter tokens.
7. Light Arabic prefix stripping ("ال", "وال", "بال", "لل") for tokens longer than 4 letters.
8. Map common synonyms (شنطة→حقيبه, جوال→هاتف, bag→حقيبه …) to one canonical token.
"""

import re
import unicodedata

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_PUNCTUATION = re.compile(r"[^\w\s]|_", re.UNICODE)
_WHITESPACE = re.compile(r"\s+")

_CHAR_MAP = str.maketrans(
    {
        "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
        "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي",
        "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
        "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4", "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
    }
)

STOP_WORDS: frozenset[str] = frozenset(
    {
        # Arabic (already normalized form)
        "في", "من", "على", "الى", "عن", "مع", "او", "و", "ثم", "هذا", "هذه", "ذلك", "تلك", "التي", "الذي",
        "كان", "كانت", "فيه", "فيها", "به", "بها", "له", "لها", "عند", "قرب", "بجانب", "داخل", "لون", "نوع",
        "يوجد", "توجد", "تم", "لقد", "قد", "انا", "لي", "اللون", "حوالي", "تقريبا", "جدا", "كل", "بعض",
        # English
        "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "with", "is", "it", "my", "was", "for",
        "near", "has", "have", "this", "that", "color", "colour", "some", "very",
    }
)

# Canonical synonyms: every variant on the left becomes the token on the right.
SYNONYMS: dict[str, str] = {
    # bags
    "شنطه": "حقيبه", "شنطة": "حقيبه", "حقيبة": "حقيبه", "bag": "حقيبه", "backpack": "حقيبه", "جنطه": "حقيبه",
    "suitcase": "حقيبه", "luggage": "حقيبه", "باك": "حقيبه",
    # phones
    "جوال": "هاتف", "موبايل": "هاتف", "تلفون": "هاتف", "phone": "هاتف", "mobile": "هاتف", "smartphone": "هاتف",
    "iphone": "ايفون", "ايفون": "ايفون",
    # audio
    "سماعه": "سماعات", "سماعة": "سماعات", "earbuds": "سماعات", "headphones": "سماعات", "airpods": "سماعات",
    "ايربودز": "سماعات",
    # wallets
    "محفظه": "محفظه", "wallet": "محفظه", "بوك": "محفظه",
    # keys
    "مفتاح": "مفاتيح", "key": "مفاتيح", "keys": "مفاتيح", "ميدالية": "ميداليه",
    # watches / eyewear
    "watch": "ساعه", "ساعة": "ساعه", "glasses": "نظاره", "نظارة": "نظاره", "نظارات": "نظاره", "sunglasses": "نظاره",
    # computers
    "laptop": "لابتوب", "لاب": "لابتوب", "حاسوب": "لابتوب", "كمبيوتر": "لابتوب", "macbook": "لابتوب",
    "ipad": "ايباد", "tablet": "ايباد", "تابلت": "ايباد",
    # descriptive
    "sticker": "ملصق", "ستيكر": "ملصق", "ملصقات": "ملصق", "leather": "جلد", "جلديه": "جلد", "جلدي": "جلد",
    "scratch": "خدش", "خدوش": "خدش", "broken": "مكسور", "case": "غطاء", "كفر": "غطاء", "جراب": "غطاء",
    "black": "اسود", "سوداء": "اسود", "سودا": "اسود", "white": "ابيض", "بيضاء": "ابيض",
}

_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")


def normalize_arabic(text: str) -> str:
    """Apply the Arabic-specific normalization steps (2–4 of the policy)."""
    text = _DIACRITICS.sub("", text).replace(_TATWEEL, "")
    return text.translate(_CHAR_MAP)


def normalize_text(text: str | None) -> str:
    """Return a clean, comparable string (empty string for None)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    text = normalize_arabic(text)
    text = _PUNCTUATION.sub(" ", text)
    return _WHITESPACE.sub(" ", text).strip()


def _strip_prefix(token: str) -> str:
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            return token[len(prefix):]
    return token


def canonical_token(token: str) -> str:
    """Synonym mapping first (raw), then after prefix stripping."""
    if token in SYNONYMS:
        return SYNONYMS[token]
    stripped = _strip_prefix(token) if len(token) > 4 else token
    return SYNONYMS.get(stripped, stripped)


def tokenize(text: str | None) -> list[str]:
    """Normalized, stop-word-free, synonym-mapped tokens (order preserved)."""
    tokens = []
    for raw in normalize_text(text).split():
        if raw in STOP_WORDS or len(raw) < 2:
            continue
        token = canonical_token(raw)
        if token and token not in STOP_WORDS:
            tokens.append(token)
    return tokens


def token_set(text: str | None) -> set[str]:
    return set(tokenize(text))
