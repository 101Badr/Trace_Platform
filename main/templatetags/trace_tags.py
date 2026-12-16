"""Template helpers shared by every app (loaded as a builtin in settings)."""

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()

STATUS_TONES = {
    # reports
    "OPEN": "info", "UNDER_REVIEW": "warning", "MATCHED": "accent", "VERIFIED": "success",
    "RETURNED": "success", "CLOSED": "muted",
    # matches
    "SUGGESTED": "info", "CONFIRMED": "success", "REJECTED": "danger",
    # claims
    "PENDING": "warning", "NEEDS_INFO": "info", "APPROVED": "success", "COMPLETED": "success",
}


@register.simple_tag
def asset(path: str) -> str:
    """Public marketing asset: served from the CDN when ASSET_CDN_URL is set, else from /static/."""
    if settings.ASSET_CDN_URL:
        return f"{settings.ASSET_CDN_URL}/{path.lstrip('/')}"
    return static(path)


@register.filter
def status_tone(status: str) -> str:
    return STATUS_TONES.get(str(status), "muted")


@register.simple_tag
def status_badge(obj, field: str = "status"):
    value = getattr(obj, field)
    label = getattr(obj, f"get_{field}_display")()
    return format_html('<span class="badge badge--{}"><span class="badge__dot"></span>{}</span>',
                       status_tone(value), label)


@register.filter
def score_level(score) -> str:
    from matching.engine.config import level_for_score

    try:
        return level_for_score(float(score))
    except (TypeError, ValueError):
        return "none"


@register.filter
def ring_offset(score, circumference: float = 276.46) -> str:
    """stroke-dashoffset for an SVG score ring (r=44 → C≈276.46).

    Returned as a string on purpose: a float would be localized ("20,38" in Arabic),
    which is not a valid SVG/CSS number.
    """
    try:
        value = max(0.0, min(100.0, float(score)))
    except (TypeError, ValueError):
        value = 0.0
    return f"{circumference * (1 - value / 100):.2f}"


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.simple_tag(takes_context=True)
def query_transform(context, **kwargs) -> str:
    """Return the current querystring with some keys replaced (used by pagination & sorting)."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    return params.urlencode()


@register.filter
def percent(value) -> str:
    try:
        return f"{float(value):.0f}%"
    except (TypeError, ValueError):
        return "—"


@register.filter
def display_name(user, fallback: str = "—") -> str:
    """Full name → username → fallback. Safe when the user is None (e.g. system activity)."""
    if not user:
        return fallback
    return user.get_full_name() or user.get_username() or fallback
