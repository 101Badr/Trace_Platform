"""Private storage for report images: reports/media/ (see main/storage.py)."""

from main.storage import app_storage


def reports_media():
    return app_storage("reports")
