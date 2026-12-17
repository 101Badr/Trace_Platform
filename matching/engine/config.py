"""
Matching engine configuration — every tunable number lives here.

The engine is a deterministic, explainable weighted-scoring algorithm written
in plain Python. It is NOT machine learning and does not analyse images.
"""

ALGORITHM_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# Weights (must sum to 1.0) — see docs/BUSINESS_RULES.md §2
# ---------------------------------------------------------------------------
WEIGHTS: dict[str, float] = {
    "category": 0.25,
    "color": 0.15,
    "location": 0.20,
    "date": 0.15,
    "brand": 0.10,
    "description": 0.15,
}
assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9, "Matching weights must sum to 100%"

FACTOR_LABELS: dict[str, str] = {
    "category": "الفئة ونوع العنصر",
    "color": "اللون",
    "location": "الموقع",
    "date": "التاريخ",
    "brand": "العلامة التجارية",
    "description": "الوصف والنص",
}

# ---------------------------------------------------------------------------
# Missing data policy
# ---------------------------------------------------------------------------
# When a factor is unknown on either side we do NOT redistribute its weight
# (that would inflate sparse reports). The factor gets a neutral credit instead,
# and `data_completeness` reports how much of the weight was actually compared.
MISSING_FACTOR_SCORE = 50.0

# ---------------------------------------------------------------------------
# Levels
# ---------------------------------------------------------------------------
LEVEL_HIGH = 85.0
LEVEL_PROBABLE = 65.0
LEVEL_LOW = 45.0
MIN_SCORE_TO_STORE = LEVEL_LOW  # below this a pair is not suggested

LEVEL_LABELS = {
    "high": "تطابق مرتفع",
    "probable": "تطابق محتمل",
    "low": "تطابق منخفض",
    "none": "غير مرشح",
}


def level_for_score(score: float) -> str:
    if score >= LEVEL_HIGH:
        return "high"
    if score >= LEVEL_PROBABLE:
        return "probable"
    if score >= LEVEL_LOW:
        return "low"
    return "none"


# ---------------------------------------------------------------------------
# Category compatibility (canonical kinds, see reports.models.CategoryKind)
# ---------------------------------------------------------------------------
SAME_CATEGORY_SCORE = 100.0
SAME_KIND_SCORE = 90.0
COMPATIBLE_KIND_SCORE = 60.0

# Symmetric pairs of kinds that people often confuse when reporting.
COMPATIBLE_KINDS: set[frozenset[str]] = {
    frozenset({"PHONES", "ELECTRONICS"}),
    frozenset({"AUDIO", "ELECTRONICS"}),
    frozenset({"WATCHES", "ELECTRONICS"}),
    frozenset({"WATCHES", "JEWELRY"}),
    frozenset({"WALLETS", "DOCUMENTS"}),
    frozenset({"WALLETS", "BAGS"}),
    frozenset({"EYEWEAR", "JEWELRY"}),
}
# "OTHER" is compatible with everything (the reporter was unsure).
WILDCARD_KIND = "OTHER"
WILDCARD_KIND_SCORE = 50.0

# ---------------------------------------------------------------------------
# Colors
# ---------------------------------------------------------------------------
COLOR_FAMILIES: list[set[str]] = [
    {"BLACK", "NAVY", "GREY"},       # dark tones are confused under artificial light
    {"GREY", "SILVER", "WHITE"},
    {"GOLD", "YELLOW", "BEIGE", "BROWN"},
    {"BLUE", "NAVY", "PURPLE"},
    {"RED", "PINK", "ORANGE"},
    {"GREEN"},
]
SAME_COLOR_SCORE = 100.0
COLOR_FAMILY_SCORE = 60.0
MULTI_COLOR_SCORE = 50.0
DIFFERENT_COLOR_SCORE = 0.0

# ---------------------------------------------------------------------------
# Dates — the found event should come after the lost event.
# ---------------------------------------------------------------------------
# Tolerance for "found before lost" caused by approximate times typed by people.
FOUND_BEFORE_LOST_TOLERANCE_HOURS = 6
# Pairs further apart than this are not candidates at all.
MAX_GAP_DAYS = 60
# Piecewise-linear decay: (hours between lost and found, score)
DATE_DECAY_POINTS: list[tuple[float, float]] = [
    (0, 100.0),
    (12, 100.0),
    (48, 85.0),
    (24 * 7, 60.0),
    (24 * 14, 30.0),
    (24 * 30, 10.0),
    (24 * MAX_GAP_DAYS, 0.0),
]
FOUND_SLIGHTLY_BEFORE_SCORE = 90.0

# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------
SAME_LOCATION_SCORE = 100.0
SAME_BUILDING_FLOOR_SCORE = 80.0
SAME_BUILDING_SCORE = 65.0
# Haversine distance bands (km → score) used when both locations have coordinates.
DISTANCE_BANDS: list[tuple[float, float]] = [
    (0.05, 85.0),
    (0.2, 70.0),
    (1.0, 50.0),
    (5.0, 25.0),
]
FAR_LOCATION_SCORE = 5.0
DIFFERENT_LOCATION_SCORE = 15.0  # different place, no coordinates to measure

# ---------------------------------------------------------------------------
# Brand
# ---------------------------------------------------------------------------
BRAND_TYPO_THRESHOLD = 0.8   # SequenceMatcher ratio considered a typo of the same brand
BRAND_TYPO_SCORE = 80.0

# ---------------------------------------------------------------------------
# Description / text
# ---------------------------------------------------------------------------
TEXT_TOKEN_WEIGHT = 0.65
TEXT_SEQUENCE_WEIGHT = 0.35
OVERLAP_DISCOUNT = 0.8   # overlap coefficient is generous on short texts; discount it
MIN_TOKENS_FOR_TEXT = 1
