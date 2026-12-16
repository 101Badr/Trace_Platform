"""
Matching app models: candidate matches, ownership claims, verification,
handover, activity log and in-app notifications.

Integrity rules enforced by the database (not only by Python):
* one Match per (lost_report, found_report) pair              → UniqueConstraint
* a found item can be handed over only once                   → Handover.found_report is OneToOne
* a claim can be handed over only once                        → Handover.claim is OneToOne
* at most one APPROVED/COMPLETED claim per found item          → conditional UniqueConstraint
* one Verification per claim                                  → OneToOne
* a report linked to a handover cannot be deleted             → on_delete=PROTECT
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse

from accounts.models import Organization
from reports.models import Report

from .storage import matching_media


class Match(models.Model):
    class Status(models.TextChoices):
        SUGGESTED = "SUGGESTED", "مقترحة"
        UNDER_REVIEW = "UNDER_REVIEW", "قيد التحقق"
        CONFIRMED = "CONFIRMED", "مؤكدة"
        REJECTED = "REJECTED", "مرفوضة"
        CLOSED = "CLOSED", "مغلقة"

    # Statuses that represent a human decision — the engine never overwrites them.
    HUMAN_DECIDED = frozenset({Status.UNDER_REVIEW, Status.CONFIRMED, Status.REJECTED, Status.CLOSED})

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="matches")
    lost_report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="lost_matches")
    found_report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="found_matches")
    score = models.DecimalField("درجة التشابه", max_digits=5, decimal_places=2)
    score_breakdown = models.JSONField("تفاصيل الدرجة", default=dict)
    data_completeness = models.DecimalField("اكتمال البيانات", max_digits=5, decimal_places=2, default=0)
    algorithm_version = models.CharField("إصدار الخوارزمية", max_length=12)
    status = models.CharField("الحالة", max_length=14, choices=Status.choices, default=Status.SUGGESTED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_matches"
    )
    review_notes = models.TextField("ملاحظات المراجعة", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "-created_at"]
        verbose_name = "مطابقة"
        verbose_name_plural = "المطابقات"
        constraints = [
            models.UniqueConstraint(fields=["lost_report", "found_report"], name="unique_match_pair"),
            models.CheckConstraint(
                condition=models.Q(score__gte=0) & models.Q(score__lte=100), name="match_score_0_100"
            ),
            models.CheckConstraint(
                condition=~models.Q(lost_report=models.F("found_report")), name="match_distinct_reports"
            ),
        ]
        indexes = [models.Index(fields=["organization", "status", "-score"], name="match_org_status_score_idx")]

    def __str__(self) -> str:
        return f"{self.lost_report.reference_number} ↔ {self.found_report.reference_number} ({self.score})"

    def clean(self):
        if self.lost_report_id and self.found_report_id:
            if self.lost_report.report_type != Report.ReportType.LOST:
                raise ValidationError("الطرف الأول في المطابقة يجب أن يكون بلاغ فقدان.")
            if self.found_report.report_type != Report.ReportType.FOUND:
                raise ValidationError("الطرف الثاني في المطابقة يجب أن يكون بلاغ عثور.")
            orgs = {self.lost_report.organization_id, self.found_report.organization_id, self.organization_id}
            if len(orgs) != 1:
                raise ValidationError("لا يمكن إنشاء مطابقة بين بلاغات من مؤسسات مختلفة.")

    def save(self, *args, **kwargs):
        self.full_clean(exclude=["score_breakdown"])
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("matching:compare", args=[self.pk])

    @property
    def level(self) -> str:
        from .engine.config import level_for_score

        return level_for_score(float(self.score))

    @property
    def level_label(self) -> str:
        from .engine.config import LEVEL_LABELS

        return LEVEL_LABELS[self.level]

    @property
    def is_open(self) -> bool:
        return self.status in {self.Status.SUGGESTED, self.Status.UNDER_REVIEW}


def claim_proof_path(instance, filename: str) -> str:
    import secrets

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"private/claims/{instance.match.organization_id}/{secrets.token_hex(10)}.{extension}"


class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "قيد المراجعة"
        NEEDS_INFO = "NEEDS_INFO", "مطلوب معلومات إضافية"
        APPROVED = "APPROVED", "مقبولة"
        REJECTED = "REJECTED", "مرفوضة"
        COMPLETED = "COMPLETED", "تم التسليم"

    OPEN_STATUSES = frozenset({Status.PENDING, Status.NEEDS_INFO})

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="claims")
    # Denormalised so the database can guarantee one approved claim per found item.
    found_report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="claims_on_item", editable=False)
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="claims")
    ownership_description = models.TextField("وصف إثبات الملكية", max_length=2000)
    hidden_details = models.TextField(
        "معلومات غير منشورة", max_length=1000, blank=True,
        help_text="مثال: محتويات الحقيبة، آخر 4 أرقام من الرقم التسلسلي، نقش داخلي.",
    )
    proof_file = models.ImageField("صورة إثبات (اختياري)", upload_to=claim_proof_path, storage=matching_media, blank=True)
    status = models.CharField("الحالة", max_length=12, choices=Status.choices, default=Status.PENDING)
    decision_reason = models.TextField("سبب القرار", blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_claims"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        verbose_name = "مطالبة ملكية"
        verbose_name_plural = "مطالبات الملكية"
        constraints = [
            models.UniqueConstraint(
                fields=["found_report"],
                condition=models.Q(status__in=["APPROVED", "COMPLETED"]),
                name="one_approved_claim_per_found_item",
            ),
            models.UniqueConstraint(
                fields=["match", "claimant"],
                condition=models.Q(status__in=["PENDING", "NEEDS_INFO"]),
                name="one_open_claim_per_match_and_claimant",
            ),
        ]

    def __str__(self) -> str:
        return f"Claim #{self.pk} on {self.match}"

    def save(self, *args, **kwargs):
        if self.match_id and not self.found_report_id:
            self.found_report_id = self.match.found_report_id
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("matching:claim_detail", args=[self.pk])

    @property
    def organization(self):
        return self.match.organization


class Verification(models.Model):
    claim = models.OneToOneField(Claim, on_delete=models.CASCADE, related_name="verification")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="verifications")
    verification_notes = models.TextField("ملاحظات التحقق", blank=True)
    checklist_results = models.JSONField("نتائج قائمة التحقق", default=dict)
    is_approved = models.BooleanField("معتمد", default=False)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تحقق"
        verbose_name_plural = "عمليات التحقق"

    def __str__(self) -> str:
        return f"Verification of claim #{self.claim_id}"


class Handover(models.Model):
    claim = models.OneToOneField(Claim, on_delete=models.PROTECT, related_name="handover")
    # OneToOne on the found report: the same physical item can never be handed over twice.
    found_report = models.OneToOneField(Report, on_delete=models.PROTECT, related_name="handover", editable=False)
    handed_over_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="handovers_done")
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="handovers_received")
    recipient_name = models.CharField("اسم المستلم كما في الهوية", max_length=120)
    identity_checked = models.BooleanField("تم التحقق من هوية المستلم", default=False)
    handover_datetime = models.DateTimeField("تاريخ ووقت التسليم")
    notes = models.TextField("ملاحظات", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-handover_datetime"]
        verbose_name = "تسليم"
        verbose_name_plural = "عمليات التسليم"

    def __str__(self) -> str:
        return f"Handover of {self.found_report.reference_number}"

    def save(self, *args, **kwargs):
        if self.claim_id and not self.found_report_id:
            self.found_report_id = self.claim.found_report_id
        super().save(*args, **kwargs)


class ActivityLog(models.Model):
    class Action(models.TextChoices):
        REPORT_CREATED = "REPORT_CREATED", "إنشاء بلاغ"
        REPORT_UPDATED = "REPORT_UPDATED", "تعديل بلاغ"
        REPORT_DELETED = "REPORT_DELETED", "حذف بلاغ"
        STATUS_CHANGED = "STATUS_CHANGED", "تغيير حالة"
        MATCH_FOUND = "MATCH_FOUND", "اكتشاف مطابقة"
        MATCH_REVIEW = "MATCH_REVIEW", "بدء التحقق"
        MATCH_CONFIRMED = "MATCH_CONFIRMED", "تأكيد مطابقة"
        MATCH_REJECTED = "MATCH_REJECTED", "رفض مطابقة"
        INFO_REQUESTED = "INFO_REQUESTED", "طلب معلومات"
        CLAIM_SUBMITTED = "CLAIM_SUBMITTED", "تقديم مطالبة"
        CLAIM_APPROVED = "CLAIM_APPROVED", "قبول مطالبة"
        CLAIM_REJECTED = "CLAIM_REJECTED", "رفض مطالبة"
        HANDOVER = "HANDOVER", "تسليم عنصر"
        MEMBER_CHANGED = "MEMBER_CHANGED", "تعديل عضوية"
        SETTINGS_CHANGED = "SETTINGS_CHANGED", "تعديل إعدادات"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="activity")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    report = models.ForeignKey(Report, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity")
    match = models.ForeignKey(Match, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity")
    action = models.CharField("الإجراء", max_length=20, choices=Action.choices)
    description = models.CharField("الوصف", max_length=255)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "سجل نشاط"
        verbose_name_plural = "سجل النشاط"
        permissions = [
            ("view_analytics", "يستطيع عرض التحليلات"),
            ("export_reports", "يستطيع تصدير التقارير CSV"),
        ]

    def __str__(self) -> str:
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.get_action_display()}"

    @property
    def icon(self) -> str:
        return {
            "REPORT_CREATED": "file-plus-2", "REPORT_UPDATED": "file-pen-line", "REPORT_DELETED": "trash-2",
            "STATUS_CHANGED": "refresh-cw", "MATCH_FOUND": "sparkles", "MATCH_REVIEW": "scan-search",
            "MATCH_CONFIRMED": "badge-check", "MATCH_REJECTED": "x-circle", "INFO_REQUESTED": "message-circle-question",
            "CLAIM_SUBMITTED": "hand", "CLAIM_APPROVED": "shield-check", "CLAIM_REJECTED": "shield-x",
            "HANDOVER": "package-check", "MEMBER_CHANGED": "users", "SETTINGS_CHANGED": "settings",
        }.get(self.action, "circle")


class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField("العنوان", max_length=120)
    message = models.CharField("الرسالة", max_length=300)
    link = models.CharField("الرابط", max_length=200, blank=True)
    is_read = models.BooleanField("مقروء", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "إشعار"
        verbose_name_plural = "الإشعارات"
        indexes = [models.Index(fields=["recipient", "is_read"], name="notif_recipient_read_idx")]

    def __str__(self) -> str:
        return f"→ {self.recipient}: {self.title}"
