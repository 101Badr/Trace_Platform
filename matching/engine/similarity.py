"""
Factor similarity functions. Each returns a `FactorScore`:

    score   0–100 similarity for this factor
    state   "match" | "partial" | "conflict" | "missing"
    detail  short Arabic explanation shown to staff on the comparison page

`missing` means at least one side did not provide the information — this is
different from `conflict`, where both sides provided values that disagree.
"""

from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher

from . import config
from .normalization import normalize_text, token_set

MATCH, PARTIAL, CONFLICT, MISSING = "match", "partial", "conflict", "missing"


@dataclass(frozen=True)
class FactorScore:
    score: float
    state: str
    detail: str

    @property
    def is_known(self) -> bool:
        return self.state != MISSING


def missing(detail: str = "المعلومة غير متوفرة في أحد البلاغين") -> FactorScore:
    return FactorScore(config.MISSING_FACTOR_SCORE, MISSING, detail)


# ---------------------------------------------------------------------------
# Generic string helpers
# ---------------------------------------------------------------------------
def sequence_ratio(a: str, b: str) -> float:
    """difflib.SequenceMatcher ratio on normalized strings (0–1)."""
    a, b = normalize_text(a), normalize_text(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def jaccard(a: set[str], b: set[str]) -> float:
    """|A ∩ B| / |A ∪ B| (0–1)."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def overlap_coefficient(a: set[str], b: set[str]) -> float:
    """|A ∩ B| / min(|A|, |B|) — fair when one description is much shorter."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


# ---------------------------------------------------------------------------
# Factors
# ---------------------------------------------------------------------------
def kinds_compatible(kind_a: str, kind_b: str) -> bool:
    if kind_a == kind_b or config.WILDCARD_KIND in (kind_a, kind_b):
        return True
    return frozenset({kind_a, kind_b}) in config.COMPATIBLE_KINDS


def category_similarity(cat_a: int | None, kind_a: str | None, cat_b: int | None, kind_b: str | None) -> FactorScore:
    if not kind_a or not kind_b:
        return missing()
    if cat_a is not None and cat_a == cat_b:
        return FactorScore(config.SAME_CATEGORY_SCORE, MATCH, "نفس الفئة")
    if kind_a == kind_b:
        return FactorScore(config.SAME_KIND_SCORE, MATCH, "فئتان مختلفتان بالاسم لكن من النوع نفسه")
    if config.WILDCARD_KIND in (kind_a, kind_b):
        return FactorScore(config.WILDCARD_KIND_SCORE, PARTIAL, "أحد البلاغين مصنف «أخرى»")
    if frozenset({kind_a, kind_b}) in config.COMPATIBLE_KINDS:
        return FactorScore(config.COMPATIBLE_KIND_SCORE, PARTIAL, "فئتان متقاربتان")
    return FactorScore(0.0, CONFLICT, "فئتان غير متوافقتين")


def color_similarity(color_a: str | None, color_b: str | None) -> FactorScore:
    if not color_a or not color_b:
        return missing("اللون غير محدد في أحد البلاغين")
    if color_a == color_b:
        return FactorScore(config.SAME_COLOR_SCORE, MATCH, "نفس اللون")
    if "MULTI" in (color_a, color_b):
        return FactorScore(config.MULTI_COLOR_SCORE, PARTIAL, "أحدهما متعدد الألوان")
    for family in config.COLOR_FAMILIES:
        if color_a in family and color_b in family:
            return FactorScore(config.COLOR_FAMILY_SCORE, PARTIAL, "لونان متقاربان قد يلتبسان")
    return FactorScore(config.DIFFERENT_COLOR_SCORE, CONFLICT, "لونان مختلفان")


BRAND_ALIASES: dict[str, str] = {
    "ابل": "apple", "آبل": "apple", "ايفون": "apple", "iphone": "apple", "macbook": "apple",
    "سامسونج": "samsung", "سامسونق": "samsung", "galaxy": "samsung", "جالاكسي": "samsung",
    "هواوي": "huawei", "شاومي": "xiaomi", "سوني": "sony", "ديل": "dell", "لينوفو": "lenovo",
    "سامسونايت": "samsonite", "نايكي": "nike", "اديداس": "adidas", "رايبان": "ray-ban", "rayban": "ray-ban",
    "كاسيو": "casio", "رولكس": "rolex", "تويوتا": "toyota", "هيونداي": "hyundai", "جوتشي": "gucci",
    "بوز": "bose", "بيتس": "beats", "لويس فيتون": "louis vuitton", "مونت بلانك": "montblanc",
}


def canonical_brand(brand: str | None) -> str:
    value = normalize_text(brand)
    return BRAND_ALIASES.get(value, value)


def brand_similarity(brand_a: str | None, brand_b: str | None) -> FactorScore:
    a, b = canonical_brand(brand_a), canonical_brand(brand_b)
    if not a or not b:
        return missing("العلامة التجارية غير مذكورة في أحد البلاغين")
    if a == b:
        return FactorScore(100.0, MATCH, "نفس العلامة التجارية")
    ratio = SequenceMatcher(None, a, b).ratio()
    if ratio >= config.BRAND_TYPO_THRESHOLD:
        return FactorScore(config.BRAND_TYPO_SCORE, PARTIAL, "اختلاف إملائي بسيط في العلامة")
    return FactorScore(0.0, CONFLICT, "علامتان تجاريتان مختلفتان")


def _interpolate(points: list[tuple[float, float]], x: float) -> float:
    """Piecewise-linear interpolation over sorted (x, y) points; clamps at both ends."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def hours_between(lost_at: datetime, found_at: datetime) -> float:
    return (found_at - lost_at).total_seconds() / 3600


def is_temporal_conflict(lost_at: datetime | None, found_at: datetime | None) -> bool:
    """True when the pair is impossible in time (found long before lost, or too far apart)."""
    if lost_at is None or found_at is None:
        return False
    gap = hours_between(lost_at, found_at)
    return gap < -config.FOUND_BEFORE_LOST_TOLERANCE_HOURS or gap > config.MAX_GAP_DAYS * 24


def date_similarity(lost_at: datetime | None, found_at: datetime | None) -> FactorScore:
    if lost_at is None or found_at is None:
        return missing("التاريخ غير متوفر")
    gap = hours_between(lost_at, found_at)
    if gap < -config.FOUND_BEFORE_LOST_TOLERANCE_HOURS:
        return FactorScore(0.0, CONFLICT, "تاريخ العثور يسبق تاريخ الفقد بفارق كبير")
    if gap < 0:
        return FactorScore(config.FOUND_SLIGHTLY_BEFORE_SCORE, PARTIAL, "العثور قبل الفقد بساعات قليلة (تقدير وقت)")
    score = _interpolate(config.DATE_DECAY_POINTS, gap)
    if gap < 24:
        detail = f"الفارق {gap:.0f} ساعة"
    else:
        detail = f"الفارق {gap / 24:.1f} يوم"
    state = MATCH if score >= 85 else (PARTIAL if score > 0 else CONFLICT)
    return FactorScore(round(score, 2), state, detail)


def description_similarity(text_a: str | None, text_b: str | None) -> FactorScore:
    """Blend of token overlap (Jaccard / overlap coefficient) and SequenceMatcher."""
    tokens_a, tokens_b = token_set(text_a), token_set(text_b)
    if len(tokens_a) < config.MIN_TOKENS_FOR_TEXT or len(tokens_b) < config.MIN_TOKENS_FOR_TEXT:
        return missing("الوصف غير كافٍ للمقارنة")
    jac = jaccard(tokens_a, tokens_b)
    overlap = overlap_coefficient(tokens_a, tokens_b) * config.OVERLAP_DISCOUNT
    token_score = max(jac, overlap)
    seq = SequenceMatcher(None, " ".join(sorted(tokens_a)), " ".join(sorted(tokens_b))).ratio()
    score = 100 * (config.TEXT_TOKEN_WEIGHT * token_score + config.TEXT_SEQUENCE_WEIGHT * seq)
    shared = sorted(tokens_a & tokens_b)
    if shared:
        detail = "كلمات مشتركة: " + "، ".join(shared[:6])
    else:
        detail = "لا توجد كلمات مشتركة واضحة"
    state = MATCH if score >= 70 else (PARTIAL if score >= 30 else CONFLICT)
    return FactorScore(round(score, 2), state, detail)
