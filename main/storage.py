"""Private upload storage, one folder per app.

Uploads live with the app that owns them (settings.APP_MEDIA_ROOTS):
  accounts → accounts/media/   (organization logos, avatars)
  reports  → reports/media/    (report images)
  matching → matching/media/   (ownership proofs)

Nothing here is reachable by URL: MEDIA_URL is not routed and staticfiles only
serves <app>/static/. Every file is streamed by a view that checks the user's
organization and role first (accounts:avatar, reports:image, matching:claim_proof…).

Cloud option (django-storages + Cloudflare R2): when the R2_* settings are filled in
.env, app_storage() returns a private S3Storage on R2 instead of the local folder,
with the same "<app>/..." layout. Views and models do not change.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class AppMediaStorage(FileSystemStorage):
    """FileSystemStorage rooted at settings.APP_MEDIA_ROOTS[app_label].

    The root is read from settings on every access (not cached), so tests can
    point it at a temporary folder with override_settings(APP_MEDIA_ROOTS=…).
    """

    def __init__(self, app_label: str):
        self.app_label = app_label
        super().__init__()

    @property
    def base_location(self):
        return str(settings.APP_MEDIA_ROOTS[self.app_label])

    @property
    def location(self):
        return os.path.abspath(self.base_location)


def cloud_media_enabled() -> bool:
    """True when the private uploads live in Cloudflare R2 (all R2_* media settings are set)."""
    return bool(getattr(settings, "CLOUD_MEDIA", False))


def _r2_options(bucket: str) -> dict:
    """django-storages S3Storage options for a Cloudflare R2 bucket (S3-compatible API)."""
    from botocore.config import Config

    return {
        "bucket_name": bucket,
        "endpoint_url": f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        "access_key": settings.R2_ACCESS_KEY_ID,
        "secret_key": settings.R2_SECRET_ACCESS_KEY,
        "region_name": "auto",
        "default_acl": None,  # R2 has no object ACLs; access is decided per bucket
        "client_config": Config(
            signature_version="s3v4",
            s3={"addressing_style": "virtual"},
            # R2 accepts only the checksums S3 requires, not boto3's newer defaults.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    }


def private_cloud_storage(app_label: str):
    """Private R2 storage for one app's uploads, under the "<app_label>/" prefix of R2_MEDIA_BUCKET.

    The bucket must stay private (no public r2.dev URL). Files are never linked directly:
    the same permission-checked views stream them with storage.open(), exactly as on disk.
    Signed URLs (querystring_auth) are kept short in case a URL is ever generated.
    """
    from storages.backends.s3 import S3Storage

    return S3Storage(location=app_label, file_overwrite=False, querystring_auth=True,
                     querystring_expire=300, **_r2_options(settings.R2_MEDIA_BUCKET))


def public_cloud_storage():
    """Public R2 storage for marketing files only (landing videos) in R2_PUBLIC_BUCKET. Never for uploads."""
    from storages.backends.s3 import S3Storage

    return S3Storage(querystring_auth=False, file_overwrite=True, **_r2_options(settings.R2_PUBLIC_BUCKET))


def app_storage(app_label: str):
    """Storage for an app's private uploads: Cloudflare R2 when configured, else <app>/media/ on disk."""
    if cloud_media_enabled():
        return private_cloud_storage(app_label)
    return AppMediaStorage(app_label)
