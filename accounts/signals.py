"""Keep profiles and role groups in sync with users and memberships."""

from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Membership, UserProfile
from .roles import sync_user_groups


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


@receiver(post_save, sender=Membership)
@receiver(post_delete, sender=Membership)
def sync_groups_on_membership_change(sender, instance, **kwargs):
    sync_user_groups(instance.user)
