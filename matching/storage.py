"""Private storage for ownership proofs attached to claims: matching/media/ (see main/storage.py)."""

from main.storage import app_storage


def matching_media():
    return app_storage("matching")
