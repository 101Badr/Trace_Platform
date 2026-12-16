from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _create_role_groups(sender, **kwargs):
    """Create / refresh the role groups once every app's permissions exist.

    post_migrate is sent once per app; permissions of an app are created when
    that app's signal fires, so we wait for "matching" — the last project app.
    """
    if sender.name != "matching":
        return
    from .roles import sync_role_groups

    sync_role_groups()


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "الحسابات والمؤسسات"

    def ready(self):
        from . import signals  # noqa: F401

        post_migrate.connect(_create_role_groups, dispatch_uid="trace_create_role_groups")
