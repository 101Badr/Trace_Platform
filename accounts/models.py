"""
Accounts models: organizations (tenants), memberships, profiles and invitations.

A user can belong to several organizations through `Membership`. The role on
the membership decides *where* the user may act; Django permissions (granted
through Groups or individually) decide *what kind* of action is allowed.
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .storage import accounts_media


def _random_code(length: int = 8) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no ambiguous 0/O/1/I
    return "".join(secrets.choice(alphabet) for _ in range(length))


def organization_logo_path(instance, filename: str) -> str:
    return f"private/org-logos/{instance.slug}/{filename}"


def avatar_path(instance, filename: str) -> str:
    return f"private/avatars/{instance.user_id}/{filename}"


class Organization(models.Model):
    """A tenant: one airport, university, hotel… with its own isolated data."""

    class OrganizationType(models.TextChoices):
        AIRPORT = "AIRPORT", "مطار"
        UNIVERSITY = "UNIVERSITY", "جامعة"
        HOTEL = "HOTEL", "فندق"
        HOSPITAL = "HOSPITAL", "مستشفى"
        SCHOOL = "SCHOOL", "مدرسة"
        MALL = "MALL", "مجمع تجاري"
        TRANSIT = "TRANSIT", "محطة نقل"
        EVENTS = "EVENTS", "فعاليات ومعارض"
        OTHER = "OTHER", "أخرى"

    name = models.CharField("اسم المؤسسة", max_length=150)
    slug = models.SlugField("المعرّف", max_length=160, unique=True, allow_unicode=True)
    organization_type = models.CharField(
        "نوع المؤسسة", max_length=20, choices=OrganizationType.choices, default=OrganizationType.OTHER
    )
    logo = models.ImageField("الشعار", upload_to=organization_logo_path, storage=accounts_media, blank=True)
    email = models.EmailField("البريد الإلكتروني", blank=True)
    phone = models.CharField("الهاتف", max_length=30, blank=True)
    address = models.CharField("العنوان", max_length=255, blank=True)
    join_code = models.CharField("رمز انضمام الأعضاء", max_length=12, unique=True, default=_random_code)
    allow_member_join = models.BooleanField(
        "السماح للأفراد بالانضمام كأعضاء برمز المؤسسة", default=True
    )
    is_demo = models.BooleanField("بيانات تجريبية", default=False)
    is_active = models.BooleanField("نشطة", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "مؤسسة"
        verbose_name_plural = "المؤسسات"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name, allow_unicode=True) or "org"
            candidate = base
            while Organization.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{secrets.token_hex(2)}"
            self.slug = candidate
        super().save(*args, **kwargs)

    def regenerate_join_code(self) -> str:
        self.join_code = _random_code()
        self.save(update_fields=["join_code", "updated_at"])
        return self.join_code


class Membership(models.Model):
    """Links a user to an organization with exactly one role."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "مدير المؤسسة"
        STAFF = "STAFF", "موظف"
        REVIEWER = "REVIEWER", "مراجع"
        MEMBER = "MEMBER", "عضو"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField("الدور", max_length=12, choices=Role.choices, default=Role.MEMBER)
    is_active = models.BooleanField("نشطة", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["organization__name", "user__username"]
        verbose_name = "عضوية"
        verbose_name_plural = "العضويات"
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="unique_membership_per_org"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.get_role_display()})"

    @property
    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_member_role(self) -> bool:
        return self.role == self.Role.MEMBER

    @property
    def is_team(self) -> bool:
        """Admin, staff and reviewers work on the whole organization's records."""
        return self.role in {self.Role.ADMIN, self.Role.STAFF, self.Role.REVIEWER}


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField("الجوال", max_length=30, blank=True)
    avatar = models.ImageField("الصورة الشخصية", upload_to=avatar_path, storage=accounts_media, blank=True)
    active_organization = models.ForeignKey(
        Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="المؤسسة النشطة",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ملف شخصي"
        verbose_name_plural = "الملفات الشخصية"

    def __str__(self) -> str:
        return f"Profile<{self.user}>"

    @property
    def display_name(self) -> str:
        return self.user.get_full_name() or self.user.username

    @property
    def initials(self) -> str:
        name = self.display_name.strip()
        parts = name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return name[:2].upper()


def _invitation_token() -> str:
    return secrets.token_urlsafe(24)


def _invitation_expiry():
    return timezone.now() + timedelta(days=7)


class Invitation(models.Model):
    """A trusted, single-use link created by an organization admin with a chosen role."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField("البريد (اختياري)", blank=True)
    role = models.CharField("الدور", max_length=12, choices=Membership.Role.choices, default=Membership.Role.STAFF)
    token = models.CharField(max_length=64, unique=True, default=_invitation_token, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="sent_invitations"
    )
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(default=_invitation_expiry)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "دعوة"
        verbose_name_plural = "الدعوات"

    def __str__(self) -> str:
        return f"Invitation({self.organization}, {self.role})"

    @property
    def is_usable(self) -> bool:
        return self.accepted_at is None and self.expires_at > timezone.now()

    def get_absolute_url(self) -> str:
        return reverse("accounts:accept_invitation", args=[self.token])
