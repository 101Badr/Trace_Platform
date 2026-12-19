"""
Matching views: matches, side-by-side comparison, claims, verification,
handover, notifications, activity log and analytics.
"""

import csv
import mimetypes

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import has_org_perm, org_permission_required, organization_required
from accounts.roles import HANDOVER_ROLES, REVIEW_ROLES, TEAM_ROLES
from reports.models import COLOR_SWATCHES, Report

from . import analytics
from .engine import config as engine_config
from .forms import ClaimDecisionForm, ClaimForm, HandoverForm, MatchFilterForm, MatchNoteForm
from .models import ActivityLog, Claim, Match, Notification
from .services import (
    VERIFICATION_CHECKLIST,
    WorkflowError,
    confirm_match,
    decide_claim,
    record_handover,
    reject_match,
    request_more_info,
    start_review,
    submit_claim,
    update_claim,
)

PAGE_SIZE = 12


def scoped_matches(request):
    queryset = Match.objects.filter(organization=request.organization)
    if request.membership.role not in TEAM_ROLES:
        queryset = queryset.filter(lost_report__reporter=request.user)
    return queryset


def scoped_claims(request):
    queryset = Claim.objects.filter(match__organization=request.organization)
    if request.membership.role not in TEAM_ROLES:
        queryset = queryset.filter(claimant=request.user)
    return queryset


# ---------------------------------------------------------------------------
# Matches
# ---------------------------------------------------------------------------
@org_permission_required("matching.view_match")
def match_list(request):
    form = MatchFilterForm(request.GET or None, organization=request.organization)
    queryset = scoped_matches(request).select_related(
        "lost_report__category", "found_report__category", "lost_report__location", "found_report__location",
    ).prefetch_related("lost_report__images", "found_report__images")
    status_default = not request.GET.get("status")
    sort = "-score"
    if form.is_bound and form.is_valid():
        data = form.cleaned_data
        if data.get("min_score"):
            queryset = queryset.filter(score__gte=int(data["min_score"]))
        if data.get("status"):
            queryset = queryset.filter(status=data["status"])
        if data.get("category"):
            queryset = queryset.filter(Q(lost_report__category=data["category"]) | Q(found_report__category=data["category"]))
        if data.get("location"):
            queryset = queryset.filter(Q(lost_report__location=data["location"]) | Q(found_report__location=data["location"]))
        if data.get("date_from"):
            queryset = queryset.filter(created_at__date__gte=data["date_from"])
        if data.get("date_to"):
            queryset = queryset.filter(created_at__date__lte=data["date_to"])
        sort = data.get("sort") or sort
    if status_default:
        queryset = queryset.exclude(status__in=[Match.Status.REJECTED, Match.Status.CLOSED])
    page = Paginator(queryset.order_by(sort, "-pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "matching/match_list.html", {
        "form": form, "page": page, "is_team": request.membership.role in TEAM_ROLES,
        "thresholds": {"high": engine_config.LEVEL_HIGH, "probable": engine_config.LEVEL_PROBABLE,
                       "low": engine_config.LEVEL_LOW},
    })


@org_permission_required("matching.view_match")
def match_compare(request, pk):
    match = get_object_or_404(
        scoped_matches(request).select_related(
            "lost_report__category", "found_report__category", "lost_report__location", "found_report__location",
            "lost_report__reporter", "found_report__reporter", "reviewed_by",
        ),
        pk=pk,
    )
    is_team = request.membership.role in TEAM_ROLES
    can_review = has_org_perm(request, "matching.change_match", REVIEW_ROLES)
    breakdown = match.score_breakdown.get("factors", {})
    claims = match.claims.select_related("claimant", "reviewed_by").order_by("-submitted_at")
    my_open_claim = claims.filter(claimant=request.user, status__in=Claim.OPEN_STATUSES).first()
    is_owner = match.lost_report.reporter_id == request.user.pk
    can_claim = (
        has_org_perm(request, "matching.add_claim")
        and (is_owner or is_team)
        and match.status not in {Match.Status.REJECTED, Match.Status.CLOSED}
        and not match.found_report.is_terminal
        and my_open_claim is None
    )
    context = {
        "match": match,
        "lost": match.lost_report,
        "found": match.found_report,
        "lost_images": match.lost_report.images.all(),
        # Members never see photos or descriptions of the found item before approval (anti-fraud).
        "found_images": match.found_report.images.all() if is_team else [],
        "breakdown": breakdown,
        "factor_order": list(engine_config.WEIGHTS.keys()),
        "is_team": is_team,
        "can_review": can_review and match.status in {Match.Status.SUGGESTED, Match.Status.UNDER_REVIEW,
                                                      Match.Status.CONFIRMED}
                      and not match.found_report.is_terminal,
        "can_view_private": has_org_perm(request, "reports.view_private_details", REVIEW_ROLES),
        "claims": claims if is_team else claims.filter(claimant=request.user),
        "can_claim": can_claim,
        "my_open_claim": my_open_claim,
        "checklist": VERIFICATION_CHECKLIST,
        "history": ActivityLog.objects.filter(organization=request.organization, match=match).select_related("user")[:15],
        "note_form": MatchNoteForm(),
        "color_swatches": COLOR_SWATCHES,
        "level_thresholds": (engine_config.LEVEL_HIGH, engine_config.LEVEL_PROBABLE, engine_config.LEVEL_LOW),
    }
    return render(request, "matching/match_compare.html", context)


@require_POST
@org_permission_required("matching.change_match", REVIEW_ROLES)
def match_action(request, pk, action):
    match = get_object_or_404(
        Match.objects.filter(organization=request.organization).select_related("lost_report", "found_report"), pk=pk)
    form = MatchNoteForm(request.POST, require_note=action in {"reject", "request_info"})
    if not form.is_valid():
        messages.error(request, "اكتب سبب الرفض أو المعلومات المطلوبة قبل المتابعة.")
        return redirect(match)
    note = form.cleaned_data["note"]
    handlers = {
        "start_review": (lambda: start_review(match, request.user, note), "بدأ التحقق من المطابقة."),
        "confirm": (lambda: confirm_match(match, request.user, note), "تم تأكيد المطابقة وإشعار صاحب البلاغ."),
        "reject": (lambda: reject_match(match, request.user, note), "تم رفض المطابقة وإعادة البلاغات للمتابعة."),
        "request_info": (lambda: request_more_info(match, request.user, note), "تم إرسال طلب المعلومات لصاحب البلاغ."),
    }
    if action not in handlers:
        raise Http404
    handler, success_message = handlers[action]
    try:
        handler()
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, success_message)
    return redirect(match)


# ---------------------------------------------------------------------------
# Claims
# ---------------------------------------------------------------------------
@org_permission_required("matching.add_claim")
def claim_create(request, match_pk):
    match = get_object_or_404(scoped_matches(request).select_related("lost_report", "found_report"), pk=match_pk)
    is_owner = match.lost_report.reporter_id == request.user.pk
    if not is_owner and request.membership.role not in TEAM_ROLES:
        raise PermissionDenied
    form = ClaimForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if form.is_valid():
            try:
                claim = submit_claim(
                    match, claimant=match.lost_report.reporter,
                    ownership_description=form.cleaned_data["ownership_description"],
                    hidden_details=form.cleaned_data["hidden_details"],
                    proof_file=form.cleaned_data.get("proof_file"), actor=request.user,
                )
            except WorkflowError as error:
                messages.error(request, str(error))
                return redirect(match)
            messages.success(request, "تم إرسال مطالبة الملكية. سيراجعها فريق المفقودات ويبلغك بالنتيجة.")
            return redirect(claim)
        messages.error(request, "تعذر إرسال المطالبة. راجع الحقول.")
    return render(request, "matching/claim_form.html", {"form": form, "match": match, "is_owner": is_owner})


@org_permission_required("matching.view_claim")
def claim_list(request):
    queryset = scoped_claims(request).select_related(
        "match__lost_report__category", "match__found_report", "claimant", "reviewed_by")
    status = request.GET.get("status", "")
    if status in Claim.Status.values:
        queryset = queryset.filter(status=status)
    elif request.membership.role in TEAM_ROLES and status != "all":
        status = "open"
        queryset = queryset.filter(status__in=[*Claim.OPEN_STATUSES, Claim.Status.APPROVED])
    page = Paginator(queryset.order_by("submitted_at" if status == "open" else "-submitted_at"), PAGE_SIZE).get_page(
        request.GET.get("page"))
    return render(request, "matching/claim_list.html", {
        "page": page, "status": status, "statuses": Claim.Status.choices,
        "is_team": request.membership.role in TEAM_ROLES,
    })


@org_permission_required("matching.view_claim")
def claim_detail(request, pk):
    claim = get_object_or_404(
        scoped_claims(request).select_related(
            "match__lost_report__category", "match__found_report__category", "match__lost_report__location",
            "match__found_report__location", "claimant", "reviewed_by"),
        pk=pk,
    )
    match = claim.match
    is_team = request.membership.role in TEAM_ROLES
    can_decide = has_org_perm(request, "matching.change_claim", REVIEW_ROLES) and claim.status in Claim.OPEN_STATUSES
    can_handover = (
        has_org_perm(request, "matching.add_handover", HANDOVER_ROLES)
        and claim.status == Claim.Status.APPROVED
        and not hasattr(match.found_report, "handover")
    )
    return render(request, "matching/claim_detail.html", {
        "claim": claim,
        "match": match,
        "is_team": is_team,
        "can_decide": can_decide,
        "can_handover": can_handover,
        "can_edit": claim.claimant_id == request.user.pk and claim.status in Claim.OPEN_STATUSES,
        "can_view_private": has_org_perm(request, "reports.view_private_details", REVIEW_ROLES),
        "decision_form": ClaimDecisionForm() if can_decide else None,
        "verification": getattr(claim, "verification", None),
        "handover": getattr(claim, "handover", None),
        "checklist": VERIFICATION_CHECKLIST,
    })


@org_permission_required("matching.add_claim")
def claim_update(request, pk):
    claim = get_object_or_404(scoped_claims(request).select_related("match"), pk=pk, claimant=request.user)
    if claim.status not in Claim.OPEN_STATUSES:
        messages.error(request, "لا يمكن تعديل مطالبة تمت مراجعتها.")
        return redirect(claim)
    form = ClaimForm(request.POST or None, request.FILES or None, instance=claim)
    if request.method == "POST" and form.is_valid():
        try:
            update_claim(claim, form.cleaned_data["ownership_description"], form.cleaned_data["hidden_details"],
                         form.cleaned_data.get("proof_file"))
        except WorkflowError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "تم تحديث المطالبة وإعادتها للمراجعة.")
        return redirect(claim)
    return render(request, "matching/claim_form.html", {"form": form, "match": claim.match, "claim": claim,
                                                        "is_owner": True})


@require_POST
@org_permission_required("matching.change_claim", REVIEW_ROLES)
def claim_decide(request, pk):
    claim = get_object_or_404(Claim.objects.filter(match__organization=request.organization), pk=pk)
    if not request.user.has_perm("matching.add_verification") and request.POST.get("decision") == "approve":
        raise PermissionDenied
    form = ClaimDecisionForm(request.POST)
    if not form.is_valid():
        errors = " ".join(e for errs in form.errors.values() for e in errs)
        messages.error(request, errors or "راجع القرار والملاحظات.")
        return redirect(claim)
    try:
        decide_claim(claim, request.user, form.cleaned_data["decision"], form.cleaned_data["notes"], form.checklist())
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        labels = {"approve": "تم اعتماد الملكية. يمكن الآن توثيق التسليم.", "reject": "تم رفض المطالبة.",
                  "need_info": "تم طلب معلومات إضافية من صاحب المطالبة."}
        messages.success(request, labels[form.cleaned_data["decision"]])
    return redirect(claim)


@org_permission_required("matching.add_handover", HANDOVER_ROLES)
def handover_create(request, pk):
    claim = get_object_or_404(
        Claim.objects.filter(match__organization=request.organization).select_related(
            "match__lost_report", "match__found_report__category", "claimant"),
        pk=pk,
    )
    if claim.status != Claim.Status.APPROVED or not hasattr(claim, "verification"):
        messages.error(request, "لا يمكن تسليم العنصر قبل اعتماد التحقق من الملكية.")
        return redirect(claim)
    initial = {"handover_datetime": timezone.localtime().replace(second=0, microsecond=0),
               "recipient_name": claim.claimant.get_full_name()}
    form = HandoverForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            record_handover(claim, request.user, **form.cleaned_data)
        except WorkflowError as error:
            messages.error(request, str(error))
            return redirect(claim)
        messages.success(request, "تم توثيق التسليم بنجاح. تم تحديث حالة البلاغين إلى «تم التسليم».")
        return redirect(claim)
    return render(request, "matching/handover_form.html", {"form": form, "claim": claim, "match": claim.match})


@organization_required
def claim_proof(request, pk):
    claim = get_object_or_404(scoped_claims(request), pk=pk)
    if not claim.proof_file:
        raise Http404
    if claim.claimant_id != request.user.pk and not has_org_perm(request, "matching.change_claim", REVIEW_ROLES):
        raise Http404
    content_type = mimetypes.guess_type(claim.proof_file.name)[0] or "application/octet-stream"
    return FileResponse(claim.proof_file.open("rb"), content_type=content_type)


# ---------------------------------------------------------------------------
# Notifications & activity
# ---------------------------------------------------------------------------
@organization_required
def notification_list(request):
    notifications = Notification.objects.filter(recipient=request.user, organization=request.organization)
    page = Paginator(notifications, 15).get_page(request.GET.get("page"))
    return render(request, "matching/notifications.html", {"page": page})


@require_POST
@organization_required
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    if notification.link.startswith("/"):
        return redirect(notification.link)
    return redirect("matching:notifications")


@require_POST
@organization_required
def notification_read_all(request):
    count = Notification.objects.filter(recipient=request.user, organization=request.organization,
                                        is_read=False).update(is_read=True)
    messages.success(request, f"تم تحديد {count} إشعار كمقروء.")
    return redirect("matching:notifications")


@org_permission_required("matching.view_activitylog", TEAM_ROLES)
def activity_log(request):
    entries = ActivityLog.objects.filter(organization=request.organization).select_related("user", "report", "match")
    action = request.GET.get("action", "")
    if action in ActivityLog.Action.values:
        entries = entries.filter(action=action)
    page = Paginator(entries, 25).get_page(request.GET.get("page"))
    return render(request, "matching/activity_log.html", {"page": page, "action": action,
                                                          "actions": ActivityLog.Action.choices})


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------
@org_permission_required("matching.view_analytics", TEAM_ROLES)
def analytics_view(request):
    period = request.GET.get("period", analytics.DEFAULT_PERIOD)
    if period not in analytics.PERIODS:
        period = analytics.DEFAULT_PERIOD
    label, days, since = analytics.period_bounds(period)
    organization = request.organization
    trend = analytics.reports_trend(organization, days or 365)
    categories = analytics.top_categories(organization, since, limit=8)
    locations = analytics.location_distribution(organization, since)
    statuses = analytics.status_distribution(organization, since)
    chart_data = {
        "trend": trend,
        "categories": {"labels": [c["category__name"] for c in categories],
                       "lost": [c["lost"] for c in categories], "found": [c["found"] for c in categories]},
        "locations": {"labels": [l["location__name"] for l in locations], "values": [l["total"] for l in locations]},
        "statuses": {"labels": [s["label"] for s in statuses], "values": [s["total"] for s in statuses],
                     "keys": [s["status"] for s in statuses]},
    }
    return render(request, "matching/analytics.html", {
        "metrics": analytics.organization_metrics(organization, since),
        "period": period, "period_label": label, "periods": analytics.PERIODS,
        "chart_data": chart_data, "categories": categories, "locations": locations,
        "can_export": has_org_perm(request, "matching.export_reports", TEAM_ROLES),
        "needs_charts": True,
    })


@org_permission_required("matching.export_reports", TEAM_ROLES)
def analytics_export(request):
    """CSV of the organization's reports in the selected period. Private details are never exported."""
    period = request.GET.get("period", analytics.DEFAULT_PERIOD)
    _label, _days, since = analytics.period_bounds(period)
    reports = Report.objects.filter(organization=request.organization).select_related("category", "location")
    if since is not None:
        reports = reports.filter(created_at__gte=since)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="trace-reports-{timezone.localdate():%Y%m%d}.csv"'
    response.write("﻿")  # UTF-8 BOM so Excel shows Arabic correctly
    writer = csv.writer(response)
    writer.writerow(["الرقم المرجعي", "النوع", "العنصر", "الفئة", "اللون", "العلامة", "الموقع", "تاريخ الحدث",
                     "الحالة", "تاريخ الإنشاء"])
    for report in reports.order_by("-created_at"):
        writer.writerow([
            report.reference_number, report.get_report_type_display(), report.title, report.category.name,
            report.get_color_display(), report.brand, report.location.name if report.location else "",
            timezone.localtime(report.event_datetime).strftime("%Y-%m-%d %H:%M"), report.get_status_display(),
            timezone.localtime(report.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response

