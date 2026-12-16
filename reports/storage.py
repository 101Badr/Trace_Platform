"""Private storage for report images: reports/media/ (see main/storage.py)."""

from main.storage import AppMediaStorage


def reports_media():
    return AppMediaStorage("reports")
