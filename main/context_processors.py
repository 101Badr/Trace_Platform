"""Site-wide values available in every template (design-system cache-busting, CDN, landing films)."""

from functools import lru_cache
from pathlib import Path

from django.conf import settings


def _scan_static_version() -> str:
    """Newest modification time of our CSS/JS — appended as ?v= so browsers never keep stale files."""
    newest = 0
    for app in ("main", "accounts", "reports", "matching"):
        for folder in ("css", "js"):
            for path in (Path(settings.BASE_DIR) / app / "static" / app / folder).glob("*.*"):
                newest = max(newest, int(path.stat().st_mtime))
    return str(newest)


_cached_static_version = lru_cache(maxsize=1)(_scan_static_version)


def static_version() -> str:
    return _scan_static_version() if settings.DEBUG else _cached_static_version()


# Films shown in the landing-page video modal, in tab order: (key, tab label, setting name, poster).
LANDING_FILMS = (
    ("intro", "الفيديو التعريفي", "INTRO_VIDEO_URL", "main/images/posters/trace-intro.webp"),
    ("explainer", "كيف تعمل المنصة", "EXPLAINER_VIDEO_URL", "main/images/posters/trace-explainer.webp"),
    ("journey", "رحلة المستخدم", "JOURNEY_VIDEO_URL", "main/images/posters/trace-journey.webp"),
)


def landing_videos() -> list[dict]:
    films = []
    for key, label, setting, poster in LANDING_FILMS:
        url = getattr(settings, setting, "")
        if url:
            films.append({"key": key, "label": label, "url": url, "poster": poster})
    return films


def site(request):
    return {
        "STATIC_V": static_version(),
        "ASSET_CDN_URL": settings.ASSET_CDN_URL,
        "HERO_VIDEO_URL": settings.HERO_VIDEO_URL,
        "EXPLAINER_VIDEO_URL": settings.EXPLAINER_VIDEO_URL,
        "INTRO_VIDEO_URL": settings.INTRO_VIDEO_URL,
        "LANDING_VIDEOS": landing_videos(),
    }
