"""Private storage for accounts uploads: accounts/media/ (organization logos, avatars). See main/storage.py."""

from main.storage import app_storage


def accounts_media():
    """Storage for accounts uploads (used as a callable so migrations stay environment-free)."""
    return app_storage("accounts")
