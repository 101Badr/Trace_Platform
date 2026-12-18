"""
Matching & recovery services — the business logic layer between views and models.

Views stay thin: they validate forms and permissions, then call one of these
functions. Every multi-row change runs inside `transaction.atomic`.
"""

import logging
from decimal import Decimal
from datetime import timedelta
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from reports.models import CategoryKind, Report

from .engine import config
from .engine.location import Place
from .engine.scoring import IncompatiblePair, ReportFeatures, check_candidate, score_pair
from .engine.similarity import kinds_compatible
from .models import ActivityLog, Claim, Handover, Match, Notification, Verification

logger = logging.getLogger("trace.matching")

Status = Report.Status

# Forward-only chain used to move a report's status step by step through the
# state machine declared on Report.ALLOWED_TRANSITIONS.
STATUS_CHAIN = [Status.OPEN, Status.UNDER_REVIEW, Status.MATCHED, Status.VERIFIED, Status.RETURNED]


# ---------------------------------------------------------------------------
# Activity log & notifications
# ---------------------------------------------------------------------------
def log_activity(organization, action, description, *, user=None, report=None, match=None) -> ActivityLog:
    """Record an important event. Never pass confidential details in `description`."""
    return ActivityLog.objects.create(
        organization=organization, user=user, report=report, match=match, action=action, description=description[:255]
    )


def notify(recipients, organization, title: str, message: str, link: str = "") -> int:
    users = {user.pk: user for user in recipients if user is not None}
    Notification.objects.bulk_create(
        [
            Notification(recipient=user, organization=organization, title=title, message=message[:300], link=link)
            for user in users.values()
        ]
    )
    return len(users)


def organization_team(organization, roles=(Membership.Role.ADMIN, Membership.Role.REVIEWER)):
    return [
        membership.user
        for membership in Membership.objects.select_related("user").filter(
            organization=organization, role__in=roles, is_active=True
        )
    ]


def advance_status(report: Report, target: str) -> bool:
    """Move a report forward along STATUS_CHAIN until it reaches `target`.

    Returns True if the status changed. Never moves backwards.
    """
    if report.status not in STATUS_CHAIN or target not in STATUS_CHAIN:
        return False
    current_index, target_index = STATUS_CHAIN.index(report.status), STATUS_CHAIN.index(target)
    if target_index <= current_index:
        return False
    for next_status in STATUS_CHAIN[current_index + 1: target_index + 1]:
        report.transition_to(next_status, save=False)
    report.save(update_fields=["status", "updated_at"])
    return True


# ---------------------------------------------------------------------------
# Engine adapter
# ---------------------------------------------------------------------------
def build_features(report: Report) -> ReportFeatures:
    location = report.location
    place = None
    if location is not None:
        place = Place(
            location_id=location.pk,
            building=location.building,
            floor=location.floor,
            latitude=float(location.latitude) if location.latitude is not None else None,
            longitude=float(location.longitude) if location.longitude is not None else None,
        )
    return ReportFeatures(
        report_id=report.pk,
        organization_id=report.organization_id,
        report_type=report.report_type,
        status=report.status,
        category_id=report.category_id,
        category_kind=report.category.kind if report.category_id else None,
        title=report.title,
        description=report.description,
        distinguishing_marks=report.distinguishing_marks,
        color=report.color,
        brand=report.brand,
        place=place,
        event_datetime=report.event_datetime,
    )


def compatible_kinds(kind: str) -> list[str]:
    if kind == config.WILDCARD_KIND:
        return list(CategoryKind.values)
    return [other for other in CategoryKind.values if kinds_compatible(kind, other)]


@dataclass
class MatchRunSummary:
    report_id: int
    created: int = 0
    updated: int = 0
    removed: int = 0
    skipped_reason: str = ""
    new_matches: list = field(default_factory=list)

    @property
    def total_active(self) -> int:
        return self.created + self.updated


def _candidate_queryset(report: Report):
    gap = timedelta(days=config.MAX_GAP_DAYS)
    tolerance = timedelta(hours=config.FOUND_BEFORE_LOST_TOLERANCE_HOURS)
    opposite = Report.ReportType.FOUND if report.is_lost else Report.ReportType.LOST
    queryset = (
        Report.objects.filter(organization_id=report.organization_id, report_type=opposite)
        .exclude(status__in=Report.TERMINAL_STATUSES)
        .exclude(pk=report.pk)
        .filter(category__kind__in=compatible_kinds(report.category.kind))
        .select_related("category", "location")
    )
    if report.is_lost:  # found must happen after (or just before) the loss
        queryset = queryset.filter(
            event_datetime__gte=report.event_datetime - tolerance, event_datetime__lte=report.event_datetime + gap
        )
    else:  # the loss must have happened before (or just after) the finding
        queryset = queryset.filter(
            event_datetime__gte=report.event_datetime - gap, event_datetime__lte=report.event_datetime + tolerance
        )
    return queryset


def _apply_result(match: Match, result) -> None:
    # DecimalField(5, 2): go through str() so binary float noise never exceeds 2 decimal places.
    match.score = Decimal(str(round(result.score, 2)))
    match.data_completeness = Decimal(str(round(result.data_completeness, 2)))
    match.score_breakdown = result.breakdown()
    match.algorithm_version = config.ALGORITHM_VERSION


def generate_matches_for_report(report_id: int, *, actor=None, notify_users: bool = True) -> MatchRunSummary:
    """Find, score and store candidate matches for one report.

    1. read the report      2. check organization & status   3. select candidates
    4. score every pair     5. save matches                  6. never duplicate (unique pair)
    7. store the explanation 8. refresh suggestions without overwriting human decisions
    """
    summary = MatchRunSummary(report_id=report_id)
    try:
        report = Report.objects.select_related("category", "location", "organization").get(pk=report_id)
    except Report.DoesNotExist:
        summary.skipped_reason = "report not found"
        return summary
    if not report.organization.is_active:
        summary.skipped_reason = "organization inactive"
        return summary
    if report.is_terminal:
        summary.skipped_reason = "report closed or returned"
        return summary

    own_features = build_features(report)
    side = "lost_report" if report.is_lost else "found_report"
    existing = {
        (m.lost_report_id, m.found_report_id): m
        for m in Match.objects.filter(**{side: report}).prefetch_related("claims")
    }

    with transaction.atomic():
        for candidate in _candidate_queryset(report):
            lost, found = (report, candidate) if report.is_lost else (candidate, report)
            lost_f, found_f = (own_features, build_features(candidate)) if report.is_lost else (
                build_features(candidate), own_features
            )
            key = (lost.pk, found.pk)
            match = existing.pop(key, None)
            try:
                check_candidate(lost_f, found_f)
            except IncompatiblePair:
                if match is not None:
                    existing[key] = match  # handled by the clean-up loop below
                continue

            result = score_pair(lost_f, found_f)
            if result.score >= config.MIN_SCORE_TO_STORE:
                if match is None:
                    match = Match(organization_id=report.organization_id, lost_report=lost, found_report=found)
                    _apply_result(match, result)
                    match.save()
                    summary.created += 1
                    summary.new_matches.append(match)
                else:
                    _apply_result(match, result)  # status (human decision) is preserved
                    match.save()
                    summary.updated += 1
            elif match is not None:
                existing[key] = match

        # Clean-up: suggestions that no longer qualify disappear; human decisions stay.
        for match in existing.values():
            if match.status == Match.Status.SUGGESTED and not match.claims.all():
                match.delete()
                summary.removed += 1

        for match in summary.new_matches:
            log_activity(
                report.organization, ActivityLog.Action.MATCH_FOUND,
                f"مطابقة {match.level_label} ({match.score}%) بين {match.lost_report.reference_number} و{match.found_report.reference_number}",
                user=actor, report=report, match=match,
            )

    if notify_users and summary.new_matches:
        _notify_new_matches(report, summary.new_matches)
    logger.info("matching report=%s created=%s updated=%s removed=%s", report.pk, summary.created,
                summary.updated, summary.removed)
    return summary


def _notify_new_matches(report: Report, matches: list[Match]) -> None:
    organization = report.organization
    for match in matches:
        owner = match.lost_report.reporter
        notify(
            [owner], organization, "تطابق محتمل لبلاغك",
            f"وجدنا عنصراً قد يطابق بلاغك {match.lost_report.reference_number}. راجع التفاصيل وقدّم مطالبة الملكية.",
            reverse("matching:compare", args=[match.pk]),
        )
    strong = [m for m in matches if float(m.score) >= config.LEVEL_PROBABLE]
    if strong:
        best = max(strong, key=lambda m: m.score)
        notify(
            organization_team(organization), organization, "مطابقات جديدة تحتاج مراجعة",
            f"اكتشف المحرك {len(strong)} مطابقة محتملة للبلاغ {report.reference_number} (أعلاها {best.score}%).",
            reverse("matching:compare", args=[best.pk]),
        )


# ---------------------------------------------------------------------------
# Match review workflow
# ---------------------------------------------------------------------------
class WorkflowError(Exception):
    """A business rule prevented the requested action (message is user-facing Arabic)."""


def _ensure_open(match: Match) -> None:
    if not match.is_open and match.status != Match.Status.CONFIRMED:
        raise WorkflowError("هذه المطابقة مغلقة ولا يمكن تعديلها.")
    if match.lost_report.is_terminal or match.found_report.is_terminal:
        raise WorkflowError("أحد البلاغين مغلق أو تم تسليمه بالفعل.")


@transaction.atomic
def start_review(match: Match, user, notes: str = "") -> Match:
    _ensure_open(match)
    if match.status == Match.Status.SUGGESTED:
        match.status = Match.Status.UNDER_REVIEW
    match.reviewed_by = user
    if notes:
        match.review_notes = notes
    match.save()
    for report in (match.lost_report, match.found_report):
        advance_status(report, Status.UNDER_REVIEW)
    log_activity(match.organization, ActivityLog.Action.MATCH_REVIEW, f"بدء التحقق من المطابقة #{match.pk}",
                 user=user, match=match, report=match.lost_report)
    return match


@transaction.atomic
def confirm_match(match: Match, user, notes: str = "") -> Match:
    _ensure_open(match)
    match.status = Match.Status.CONFIRMED
    match.reviewed_by = user
    if notes:
        match.review_notes = notes
    match.save()
    for report in (match.lost_report, match.found_report):
        advance_status(report, Status.MATCHED)
    log_activity(match.organization, ActivityLog.Action.MATCH_CONFIRMED, f"تأكيد المطابقة #{match.pk} ({match.score}%)",
                 user=user, match=match, report=match.lost_report)
    notify([match.lost_report.reporter], match.organization, "تم تأكيد تطابق بلاغك",
           f"أكد فريق المفقودات تطابق بلاغك {match.lost_report.reference_number}. قدّم مطالبة الملكية لإكمال الاسترجاع.",
           reverse("matching:compare", args=[match.pk]))
    return match


def _reopen_if_idle(report: Report) -> None:
    """After a rejection, a report with no other live match returns to OPEN."""
    side = "lost_report" if report.is_lost else "found_report"
    still_live = Match.objects.filter(
        **{side: report}, status__in=[Match.Status.UNDER_REVIEW, Match.Status.CONFIRMED]
    ).exists()
    if not still_live and report.status in {Status.UNDER_REVIEW, Status.MATCHED}:
        report.transition_to(Status.OPEN)


@transaction.atomic
def reject_match(match: Match, user, reason: str) -> Match:
    if match.status in {Match.Status.REJECTED, Match.Status.CLOSED}:
        raise WorkflowError("هذه المطابقة مغلقة بالفعل.")
    if match.claims.filter(status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists():
        raise WorkflowError("لا يمكن رفض مطابقة لها مطالبة معتمدة.")
    match.status = Match.Status.REJECTED
    match.reviewed_by = user
    match.review_notes = reason
    match.save()
    match.claims.filter(status__in=Claim.OPEN_STATUSES).update(
        status=Claim.Status.REJECTED, decision_reason="رُفضت المطابقة: " + reason[:200], reviewed_by=user,
        reviewed_at=timezone.now(),
    )
    for report in (match.lost_report, match.found_report):
        _reopen_if_idle(report)
    log_activity(match.organization, ActivityLog.Action.MATCH_REJECTED, f"رفض المطابقة #{match.pk}",
                 user=user, match=match, report=match.lost_report)
    return match


@transaction.atomic
def request_more_info(match: Match, user, message: str) -> None:
    _ensure_open(match)
    open_claims = match.claims.filter(status=Claim.Status.PENDING)
    open_claims.update(status=Claim.Status.NEEDS_INFO, decision_reason=message[:500], reviewed_by=user,
                       reviewed_at=timezone.now())
    if match.status == Match.Status.SUGGESTED:
        match.status = Match.Status.UNDER_REVIEW
        match.save()
    log_activity(match.organization, ActivityLog.Action.INFO_REQUESTED, f"طلب معلومات إضافية للمطابقة #{match.pk}",
                 user=user, match=match, report=match.lost_report)
    notify([match.lost_report.reporter], match.organization, "مطلوب معلومات إضافية",
           f"يحتاج فريق المفقودات معلومات إضافية حول بلاغك {match.lost_report.reference_number}: {message[:150]}",
           reverse("matching:compare", args=[match.pk]))


# ---------------------------------------------------------------------------
# Claims
# ---------------------------------------------------------------------------
@transaction.atomic
def submit_claim(match: Match, claimant, ownership_description: str, hidden_details: str = "", proof_file=None,
                 actor=None) -> Claim:
    if match.status in {Match.Status.REJECTED, Match.Status.CLOSED}:
        raise WorkflowError("لا يمكن تقديم مطالبة على مطابقة مغلقة أو مرفوضة.")
    if match.found_report.is_terminal or hasattr(match.found_report, "handover"):
        raise WorkflowError("تم تسليم هذا العنصر بالفعل.")
    if Claim.objects.filter(match=match, claimant=claimant, status__in=Claim.OPEN_STATUSES).exists():
        raise WorkflowError("لديك مطالبة مفتوحة على هذه المطابقة بالفعل. يمكنك تحديثها بدلاً من إنشاء جديدة.")
    claim = Claim(match=match, claimant=claimant, ownership_description=ownership_description,
                  hidden_details=hidden_details)
    if proof_file:
        claim.proof_file = proof_file
    claim.save()
    if match.status == Match.Status.SUGGESTED:
        match.status = Match.Status.UNDER_REVIEW
        match.save()
    for report in (match.lost_report, match.found_report):
        advance_status(report, Status.UNDER_REVIEW)
    log_activity(match.organization, ActivityLog.Action.CLAIM_SUBMITTED,
                 f"مطالبة ملكية جديدة على {match.found_report.reference_number}",
                 user=actor or claimant, match=match, report=match.lost_report)
    notify(organization_team(match.organization), match.organization, "مطالبة ملكية جديدة",
           f"قُدمت مطالبة على العنصر {match.found_report.reference_number} وتحتاج إلى تحقق.",
           reverse("matching:claim_detail", args=[claim.pk]))
    return claim


@transaction.atomic
def update_claim(claim: Claim, ownership_description: str, hidden_details: str, proof_file=None) -> Claim:
    if claim.status not in Claim.OPEN_STATUSES:
        raise WorkflowError("لا يمكن تعديل مطالبة تمت مراجعتها.")
    claim.ownership_description = ownership_description
    claim.hidden_details = hidden_details
    if proof_file:
        claim.proof_file = proof_file
    claim.status = Claim.Status.PENDING
    claim.save()
    return claim


VERIFICATION_CHECKLIST = {
    "marks_match": "العلامات المميزة التي ذكرها المطالب تطابق العنصر",
    "hidden_details_match": "المعلومات غير المنشورة (المحتويات/الرقم التسلسلي) صحيحة",
    "timeline_consistent": "زمان ومكان الفقد منطقيان مع بلاغ العثور",
    "identity_confirmed": "تم التأكد من هوية المطالب",
}


@transaction.atomic
def decide_claim(claim: Claim, reviewer, decision: str, notes: str, checklist: dict[str, bool]) -> Claim:
    """decision ∈ {"approve", "reject", "need_info"}. Approval creates the Verification row."""
    claim = Claim.objects.select_for_update().select_related("match__lost_report", "match__found_report").get(pk=claim.pk)
    match = claim.match
    if claim.status not in Claim.OPEN_STATUSES:
        raise WorkflowError("تمت مراجعة هذه المطالبة مسبقاً.")
    now = timezone.now()

    if decision == "need_info":
        claim.status = Claim.Status.NEEDS_INFO
        claim.decision_reason = notes
        claim.reviewed_by, claim.reviewed_at = reviewer, now
        claim.save()
        log_activity(match.organization, ActivityLog.Action.INFO_REQUESTED, f"طلب معلومات للمطالبة #{claim.pk}",
                     user=reviewer, match=match, report=match.lost_report)
        notify([claim.claimant], match.organization, "مطلوب معلومات إضافية",
               f"يرجى تحديث مطالبتك على البلاغ {match.lost_report.reference_number}: {notes[:150]}",
               reverse("matching:claim_detail", args=[claim.pk]))
        return claim

    if decision == "reject":
        if not notes.strip():
            raise WorkflowError("اكتب سبب رفض المطالبة.")
        claim.status = Claim.Status.REJECTED
        claim.decision_reason = notes
        claim.reviewed_by, claim.reviewed_at = reviewer, now
        claim.save()
        log_activity(match.organization, ActivityLog.Action.CLAIM_REJECTED, f"رفض المطالبة #{claim.pk}",
                     user=reviewer, match=match, report=match.lost_report)
        notify([claim.claimant], match.organization, "تم رفض المطالبة",
               f"لم يتم اعتماد مطالبتك على البلاغ {match.lost_report.reference_number}. السبب: {notes[:150]}",
               reverse("matching:claim_detail", args=[claim.pk]))
        return claim

    if decision != "approve":
        raise WorkflowError("قرار غير معروف.")
    if not all(checklist.get(key) for key in VERIFICATION_CHECKLIST):
        raise WorkflowError("لا يمكن اعتماد الملكية قبل اجتياز جميع بنود قائمة التحقق.")
    if Claim.objects.filter(found_report=claim.found_report,
                            status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists():
        raise WorkflowError("يوجد مطالبة معتمدة أخرى لنفس العنصر. لا يمكن اعتماد مطالبتين متعارضتين.")

    claim.status = Claim.Status.APPROVED
    claim.decision_reason = notes
    claim.reviewed_by, claim.reviewed_at = reviewer, now
    try:
        with transaction.atomic():
            claim.save()
    except IntegrityError as exc:  # concurrent approval caught by the conditional unique constraint
        raise WorkflowError("يوجد مطالبة معتمدة أخرى لنفس العنصر.") from exc
    Verification.objects.create(claim=claim, reviewer=reviewer, verification_notes=notes,
                                checklist_results={k: bool(checklist.get(k)) for k in VERIFICATION_CHECKLIST},
                                is_approved=True)
    match.status = Match.Status.CONFIRMED
    match.reviewed_by = reviewer
    match.save()
    for report in (match.lost_report, match.found_report):
        advance_status(report, Status.VERIFIED)
    log_activity(match.organization, ActivityLog.Action.CLAIM_APPROVED,
                 f"اعتماد ملكية العنصر {match.found_report.reference_number}", user=reviewer, match=match,
                 report=match.lost_report)
    notify([claim.claimant], match.organization, "تم اعتماد مطالبتك",
           f"تم التحقق من ملكيتك للعنصر في البلاغ {match.lost_report.reference_number}. يمكنك الآن استلامه من قسم المفقودات.",
           reverse("matching:claim_detail", args=[claim.pk]))
    return claim


# ---------------------------------------------------------------------------
# Handover
# ---------------------------------------------------------------------------
@transaction.atomic
def record_handover(claim: Claim, staff_user, *, recipient_name: str, identity_checked: bool,
                    handover_datetime=None, notes: str = "") -> Handover:
    claim = Claim.objects.select_for_update().select_related(
        "match__lost_report", "match__found_report", "match__organization"
    ).get(pk=claim.pk)
    match = claim.match
    found, lost = match.found_report, match.lost_report

    if claim.status != Claim.Status.APPROVED:
        raise WorkflowError("لا يمكن تسليم العنصر قبل اعتماد مطالبة الملكية.")
    verification = getattr(claim, "verification", None)
    if verification is None or not verification.is_approved:
        raise WorkflowError("لا يمكن تسليم العنصر دون تحقق معتمد.")
    if Handover.objects.filter(found_report=found).exists():
        raise WorkflowError("تم تسليم هذا العنصر من قبل. لا يمكن تسليمه مرتين.")
    if not identity_checked:
        raise WorkflowError("يجب تأكيد التحقق من هوية المستلم.")
    handover_datetime = handover_datetime or timezone.now()
    if handover_datetime > timezone.now() + timedelta(minutes=5):
        raise WorkflowError("لا يمكن أن يكون تاريخ التسليم في المستقبل.")

    try:
        with transaction.atomic():
            handover = Handover.objects.create(
                claim=claim, found_report=found, handed_over_by=staff_user, received_by=claim.claimant,
                recipient_name=recipient_name, identity_checked=identity_checked,
                handover_datetime=handover_datetime, notes=notes,
            )
    except IntegrityError as exc:  # OneToOne(found_report) — race-proof double handover guard
        raise WorkflowError("تم تسليم هذا العنصر من قبل.") from exc

    claim.status = Claim.Status.COMPLETED
    claim.save(update_fields=["status"])
    for report in (lost, found):
        advance_status(report, Status.RETURNED)

    # Close competing matches of both items and reject competing open claims.
    competing = Match.objects.filter(Q(found_report=found) | Q(lost_report=lost)).exclude(pk=match.pk)
    competing.exclude(status=Match.Status.REJECTED).update(status=Match.Status.CLOSED, updated_at=timezone.now())
    Claim.objects.filter(found_report=found, status__in=Claim.OPEN_STATUSES).exclude(pk=claim.pk).update(
        status=Claim.Status.REJECTED, decision_reason="تم تسليم العنصر لصاحب مطالبة أخرى معتمدة.",
        reviewed_at=timezone.now(),
    )
    match.status = Match.Status.CLOSED if match.status != Match.Status.CONFIRMED else match.status
    match.save()

    log_activity(match.organization, ActivityLog.Action.HANDOVER,
                 f"تسليم العنصر {found.reference_number} إلى صاحبه (بلاغ {lost.reference_number})",
                 user=staff_user, match=match, report=lost)
    notify([claim.claimant], match.organization, "تم تسليم العنصر",
           f"تم توثيق استلامك للعنصر في البلاغ {lost.reference_number}. سعداء بعودته إليك.",
           reverse("reports:detail", args=[lost.pk]))
    return handover


def validation_message(error: ValidationError) -> str:
    return " ".join(error.messages)
