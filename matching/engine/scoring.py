"""
Weighted scoring — combines the factor similarities into one explainable result.

    final_score = Σ (factor_score × factor_weight)        (0–100)
    data_completeness = Σ weight of factors known on BOTH sides × 100

This module is pure Python (no Django imports) so it can be unit-tested and
explained in isolation. `services.py` converts Report model instances into
`ReportFeatures`.
"""

from dataclasses import dataclass, field
from datetime import datetime

from . import config
from .location import Place, location_similarity
from .similarity import (
    FactorScore,
    brand_similarity,
    category_similarity,
    color_similarity,
    date_similarity,
    description_similarity,
    is_temporal_conflict,
    kinds_compatible,
)


@dataclass(frozen=True)
class ReportFeatures:
    """The subset of a report the engine is allowed to see.

    `private_details` is deliberately absent: secret verification data must
    never influence (or leak through) the public similarity score.
    """

    report_id: int
    organization_id: int
    report_type: str  # "LOST" | "FOUND"
    status: str
    category_id: int | None
    category_kind: str | None
    title: str = ""
    description: str = ""
    distinguishing_marks: str = ""
    color: str = ""
    brand: str = ""
    place: Place | None = None
    event_datetime: datetime | None = None

    @property
    def text(self) -> str:
        return " ".join(filter(None, [self.title, self.description, self.distinguishing_marks]))


@dataclass
class MatchResult:
    score: float
    data_completeness: float
    level: str
    factors: dict[str, FactorScore] = field(default_factory=dict)

    @property
    def level_label(self) -> str:
        return config.LEVEL_LABELS[self.level]

    def breakdown(self) -> dict:
        """JSON-serialisable explanation stored on the Match row."""
        return {
            "version": config.ALGORITHM_VERSION,
            "factors": {
                name: {
                    "label": config.FACTOR_LABELS[name],
                    "weight": config.WEIGHTS[name],
                    "score": round(factor.score, 2),
                    "weighted": round(factor.score * config.WEIGHTS[name], 2),
                    "state": factor.state,
                    "detail": factor.detail,
                }
                for name, factor in self.factors.items()
            },
            "missing_policy": f"factor missing → neutral {config.MISSING_FACTOR_SCORE:.0f}",
        }

    def summary(self) -> str:
        strong = [config.FACTOR_LABELS[n] for n, f in self.factors.items() if f.state == "match"]
        weak = [config.FACTOR_LABELS[n] for n, f in self.factors.items() if f.state == "conflict"]
        parts = []
        if strong:
            parts.append("تشابه في: " + "، ".join(strong))
        if weak:
            parts.append("اختلاف في: " + "، ".join(weak))
        return " · ".join(parts) or "بيانات غير كافية لتفسير واضح"


class IncompatiblePair(Exception):
    """Raised when two reports must never be compared (hard filter)."""


def check_candidate(lost: ReportFeatures, found: ReportFeatures) -> None:
    """Hard filters applied before scoring. Raises IncompatiblePair with a reason."""
    if lost.organization_id != found.organization_id:
        raise IncompatiblePair("different organizations")
    if lost.report_type != "LOST" or found.report_type != "FOUND":
        raise IncompatiblePair("pair must be one LOST and one FOUND report")
    if lost.status in {"RETURNED", "CLOSED"} or found.status in {"RETURNED", "CLOSED"}:
        raise IncompatiblePair("closed or returned report")
    if lost.category_kind and found.category_kind and not kinds_compatible(lost.category_kind, found.category_kind):
        raise IncompatiblePair("incompatible categories")
    if is_temporal_conflict(lost.event_datetime, found.event_datetime):
        raise IncompatiblePair("temporal conflict")


def score_pair(lost: ReportFeatures, found: ReportFeatures) -> MatchResult:
    """Compute the weighted similarity of a LOST/FOUND pair (assumes check_candidate passed)."""
    factors: dict[str, FactorScore] = {
        "category": category_similarity(lost.category_id, lost.category_kind, found.category_id, found.category_kind),
        "color": color_similarity(lost.color, found.color),
        "location": location_similarity(lost.place, found.place),
        "date": date_similarity(lost.event_datetime, found.event_datetime),
        "brand": brand_similarity(lost.brand, found.brand),
        "description": description_similarity(lost.text, found.text),
    }
    total = sum(factor.score * config.WEIGHTS[name] for name, factor in factors.items())
    completeness = sum(config.WEIGHTS[name] for name, factor in factors.items() if factor.is_known) * 100
    total = round(min(max(total, 0.0), 100.0), 2)
    return MatchResult(
        score=total,
        data_completeness=round(completeness, 2),
        level=config.level_for_score(total),
        factors=factors,
    )
