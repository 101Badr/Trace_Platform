"""Private storage for accounts uploads: accounts/media/ (organization logos, avatars). See main/storage.py."""

from main.storage import AppMediaStorage


def accounts_media():
    """Storage for accounts uploads (used as a callable so migrations stay environment-free)."""
    return AppMediaStorage("accounts")
