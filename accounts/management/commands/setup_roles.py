"""Create or refresh the four role groups and their permissions (safe to run any time)."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from accounts.roles import sync_role_groups, sync_user_groups


class Command(BaseCommand):
    help = "إنشاء/تحديث مجموعات الأدوار وأذوناتها ومزامنة مجموعات المستخدمين مع عضوياتهم."

    def handle(self, *args, **options):
        for group, count in sync_role_groups().items():
            self.stdout.write(f"• {group}: {count} إذن")
        users = get_user_model().objects.filter(memberships__isnull=False).distinct()
        for user in users:
            sync_user_groups(user)
        self.stdout.write(self.style.SUCCESS(f"تمت مزامنة مجموعات {users.count()} مستخدم."))
