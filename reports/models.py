"""
Reports app models: categories, locations, lost/found reports and their images.

Every model carries (directly or through its report) an `organization`
foreign key — the backbone of TRACE's shared-database multi-tenancy.
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from accounts.models import Organization

from .storage import reports_media


class CategoryKind(models.TextChoices):
    """Platform-wide canonical kinds used by the matching engine.

    Organizations name their categories freely ("حقائب ظهر", "Laptops"…) but
    each category points to one canonical kind so two organizations' naming
    choices never break matching.
    """

    BAGS = "BAGS", "حقائب"
    PHONES = "PHONES", "هواتف"
    ELECTRONICS = "ELECTRONICS", "أجهزة إلكترونية"
    AUDIO = "AUDIO", "سماعات وصوتيات"
    WALLETS = "WALLETS", "محافظ"
    KEYS = "KEYS", "مفاتيح"
    WATCHES = "WATCHES", "ساعات"
    EYEWEAR = "EYEWEAR", "نظارات"
    JEWELRY = "JEWELRY", "مجوهرات وإكسسوارات"
    DOCUMENTS = "DOCUMENTS", "وثائق وبطاقات"
    CLOTHING = "CLOTHING", "ملابس"
    OTHER = "OTHER", "أخرى"


class Color(models.TextChoices):
    BLACK = "BLACK", "أسود"
    WHITE = "WHITE", "أبيض"
    GREY = "GREY", "رمادي"
    SILVER = "SILVER", "فضي"
    GOLD = "GOLD", "ذهبي"
    BLUE = "BLUE", "أزرق"
    NAVY = "NAVY", "كحلي"
    RED = "RED", "أحمر"
    GREEN = "GREEN", "أخضر"
    BROWN = "BROWN", "بني"
    BEIGE = "BEIGE", "بيج"
    PINK = "PINK", "وردي"
    PURPLE = "PURPLE", "بنفسجي"
    YELLOW = "YELLOW", "أصفر"
    ORANGE = "ORANGE", "برتقالي"
    MULTI = "MULTI", "متعدد الألوان"


# Swatches used by the UI (color picker chips)
COLOR_SWATCHES = {
    "BLACK": "#16191b", "WHITE": "#f4f4f2", "GREY": "#8c9599", "SILVER": "#c7cdd1", "GOLD": "#d4af37",
    "BLUE": "#3b82f6", "NAVY": "#1e2f5a", "RED": "#e04848", "GREEN": "#2f9e62", "BROWN": "#7a4e2d",
    "BEIGE": "#e2d3b5", "PINK": "#f29ab8", "PURPLE": "#8b5cf6", "YELLOW": "#f2c94c", "ORANGE": "#f2994a",
    "MULTI": "conic-gradient(#e04848,#f2c94c,#2f9e62,#3b82f6,#8b5cf6,#e04848)",
}


class Category(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField("اسم الفئة", max_length=80)
    kind = models.CharField("النوع المرجعي", max_length=20, choices=CategoryKind.choices, default=CategoryKind.OTHER)
    icon = models.CharField("أيقونة Lucide", max_length=40, default="package", help_text="مثال: backpack, smartphone")
    is_active = models.BooleanField("نشطة", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "فئة"
        verbose_name_plural = "الفئات"
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_category_name_per_org"),
        ]

    def __str__(self) -> str:
        return self.name


class Location(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="locations")
    name = models.CharField("اسم الموقع", max_length=120)
    building = models.CharField("المبنى", max_length=120, blank=True)
    floor = models.CharField("الطابق", max_length=30, blank=True)
    latitude = models.DecimalField("خط العرض", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("خط الطول", max_digits=9, decimal_places=6, null=True, blank=True)
    # Position on the organization's schematic SVG map (0–100 %), optional.
    map_x = models.PositiveSmallIntegerField("موضع X على المخطط", null=True, blank=True)
    map_y = models.PositiveSmallIntegerField("موضع Y على المخطط", null=True, blank=True)
    is_storage = models.BooleanField("موقع تخزين للموجودات", default=False)
    is_active = models.BooleanField("نشط", default=True)

    class Meta:
        ordering = ["building", "name"]
        verbose_name = "موقع"
        verbose_name_plural = "المواقع"
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_location_name_per_org"),
            models.CheckConstraint(
                condition=models.Q(latitude__isnull=True) | (models.Q(latitude__gte=-90) & models.Q(latitude__lte=90)),
                name="location_latitude_range",
            ),
            models.CheckConstraint(
                condition=models.Q(longitude__isnull=True)
                | (models.Q(longitude__gte=-180) & models.Q(longitude__lte=180)),
                name="location_longitude_range",
            ),
        ]

    def __str__(self) -> str:
        parts = [self.name]
        if self.building:
            parts.append(self.building)
        return " — ".join(parts)

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None


def _reference_number() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "TR-" + "".join(secrets.choice(alphabet) for _ in range(6))


class Report(models.Model):
    class ReportType(models.TextChoices):
        LOST = "LOST", "مفقود"
        FOUND = "FOUND", "موجود"

    class Status(models.TextChoices):
        OPEN = "OPEN", "مفتوح"
        UNDER_REVIEW = "UNDER_REVIEW", "قيد المراجعة"
        MATCHED = "MATCHED", "تمت المطابقة"
        VERIFIED = "VERIFIED", "تم التحقق"
        RETURNED = "RETURNED", "تم التسليم"
        CLOSED = "CLOSED", "مغلق"

    # Allowed status transitions — anything else is rejected (BUSINESS_RULES.md §4)
    ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        Status.OPEN: {Status.UNDER_REVIEW, Status.MATCHED, Status.CLOSED},
        Status.UNDER_REVIEW: {Status.OPEN, Status.MATCHED, Status.VERIFIED, Status.CLOSED},
        Status.MATCHED: {Status.UNDER_REVIEW, Status.VERIFIED, Status.OPEN, Status.CLOSED},
        Status.VERIFIED: {Status.RETURNED, Status.OPEN},
        Status.RETURNED: set(),
        Status.CLOSED: {Status.OPEN},
    }
    TERMINAL_STATUSES = frozenset({Status.RETURNED, Status.CLOSED})
    # Fields whose change should re-run the matching engine
    MATCHING_FIELDS = ("title", "category_id", "description", "color", "brand", "location_id", "event_datetime")

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reports")
    reference_number = models.CharField("الرقم المرجعي", max_length=12, unique=True, default=_reference_number, editable=False)
    report_type = models.CharField("نوع البلاغ", max_length=5, choices=ReportType.choices)
    title = models.CharField("اسم العنصر", max_length=120)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="reports", verbose_name="الفئة")
    description = models.TextField("الوصف", max_length=2000)
    color = models.CharField("اللون", max_length=10, choices=Color.choices, blank=True)
    brand = models.CharField("العلامة التجارية", max_length=80, blank=True)
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, blank=True, related_name="reports", verbose_name="الموقع"
    )
    location_details = models.CharField("تفاصيل المكان", max_length=200, blank=True, help_text="مثال: قرب البوابة B2")
    event_datetime = models.DateTimeField("تاريخ ووقت الفقد/العثور")
    status = models.CharField("الحالة", max_length=14, choices=Status.choices, default=Status.OPEN)
    distinguishing_marks = models.CharField("علامات مميزة ظاهرة", max_length=255, blank=True)
    private_details = models.TextField(
        "تفاصيل سرية للتحقق", blank=True, max_length=1000,
        help_text="لا تظهر إلا لصاحب البلاغ والمراجعين المخولين. مثال: محتويات الحقيبة، آخر أرقام الرقم التسلسلي.",
    )
    # Inventory (FOUND reports)
    storage_location = models.CharField("مكان التخزين", max_length=120, blank=True)
    received_at = models.DateTimeField("تاريخ الاستلام في المخزن", null=True, blank=True)
    is_demo = models.BooleanField("بيانات تجريبية", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "بلاغ"
        verbose_name_plural = "البلاغات"
        permissions = [
            ("view_private_details", "يستطيع رؤية التفاصيل السرية للبلاغات"),
            ("view_inventory", "يستطيع عرض مخزن الموجودات"),
            ("add_found_report", "يستطيع تسجيل بلاغات العثور (الموجودات)"),
        ]
        indexes = [
            models.Index(fields=["organization", "report_type", "status"], name="report_org_type_status_idx"),
            models.Index(fields=["organization", "event_datetime"], name="report_org_event_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.reference_number} · {self.title}"

    # ---- validation -------------------------------------------------------
    def clean(self):
        errors = {}
        if self.event_datetime and self.event_datetime > timezone.now() + timedelta(minutes=5):
            errors["event_datetime"] = "لا يمكن تسجيل تاريخ في المستقبل."
        if self.category_id and self.organization_id and self.category.organization_id != self.organization_id:
            errors["category"] = "الفئة المختارة لا تتبع هذه المؤسسة."
        if self.location_id and self.organization_id and self.location.organization_id != self.organization_id:
            errors["location"] = "الموقع المختار لا يتبع هذه المؤسسة."
        if self.received_at and self.received_at > timezone.now() + timedelta(minutes=5):
            errors["received_at"] = "لا يمكن أن يكون تاريخ الاستلام في المستقبل."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # Guarantee uniqueness of the generated reference number.
        if self._state.adding:
            while Report.objects.filter(reference_number=self.reference_number).exists():
                self.reference_number = _reference_number()
        super().save(*args, **kwargs)

    # ---- helpers ----------------------------------------------------------
    def get_absolute_url(self) -> str:
        return reverse("reports:detail", args=[self.pk])

    @property
    def is_lost(self) -> bool:
        return self.report_type == self.ReportType.LOST

    @property
    def is_terminal(self) -> bool:
        return self.status in self.TERMINAL_STATUSES

    @property
    def cover_image(self):
        images = getattr(self, "_prefetched_objects_cache", {}).get("images")
        if images is not None:
            return images[0] if images else None
        return self.images.first()

    @property
    def days_in_storage(self):
        if self.report_type != self.ReportType.FOUND:
            return None
        start = self.received_at or self.created_at
        return (timezone.now() - start).days

    def can_transition_to(self, new_status: str) -> bool:
        return new_status == self.status or new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    def transition_to(self, new_status: str, *, save: bool = True) -> None:
        """Change the status only along an allowed edge of the state machine."""
        if not self.can_transition_to(new_status):
            raise ValidationError(
                f"لا يمكن تغيير حالة البلاغ من «{self.get_status_display()}» إلى «{self.Status(new_status).label}»."
            )
        self.status = new_status
        if save:
            self.save(update_fields=["status", "updated_at"])

    def has_handover(self) -> bool:
        if self.report_type == self.ReportType.FOUND:
            return hasattr(self, "handover")
        return self.lost_matches.filter(claims__handover__isnull=False).exists()

    def matching_snapshot(self) -> tuple:
        return tuple(getattr(self, field) for field in self.MATCHING_FIELDS)


def report_image_path(instance, filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"private/reports/{instance.report.organization_id}/{instance.report_id}/{secrets.token_hex(8)}.{extension}"


class ReportImage(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("الصورة", upload_to=report_image_path, storage=reports_media)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "صورة بلاغ"
        verbose_name_plural = "صور البلاغات"

    def __str__(self) -> str:
        return f"Image #{self.pk} of {self.report.reference_number}"

    def get_absolute_url(self) -> str:
        """Protected URL — the view checks organization membership before streaming the file."""
        return reverse("reports:image", args=[self.pk])
