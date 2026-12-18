"""
Analytics queries — every number on the dashboard and analytics page comes
from these Django ORM aggregations (Count, Avg, aggregate, annotate, filter,
order_by). Metric definitions are documented in docs/BUSINESS_RULES.md §7.
"""

from datetime import timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from reports.models import Report

from .models import Claim, Handover, Match

PERIODS = {
    "7": ("آخر 7 أيام", 7),
    "30": ("آخر 30 يوماً", 30),
    "90": ("آخر 90 يوماً", 90),
    "365": ("آخر سنة", 365),
    "all": ("كل الفترات", None),
}
DEFAULT_PERIOD = "30"

OPEN_STATUSES = [Report.Status.OPEN, Report.Status.UNDER_REVIEW, Report.Status.MATCHED, Report.Status.VERIFIED]


def period_bounds(period_key: str):
    label, days = PERIODS.get(period_key, PERIODS[DEFAULT_PERIOD])
    since = timezone.now() - timedelta(days=days) if days else None
    return label, days, since


def organization_metrics(organization, since=None) -> dict:
    reports = Report.objects.filter(organization=organization)
    matches = Match.objects.filter(organization=organization)
    claims = Claim.objects.filter(match__organization=organization)
    handovers = Handover.objects.filter(found_report__organization=organization)
    if since is not None:
        reports = reports.filter(created_at__gte=since)
        matches = matches.filter(created_at__gte=since)
        claims = claims.filter(submitted_at__gte=since)
        handovers = handovers.filter(handover_datetime__gte=since)

    report_stats = reports.aggregate(
        total=Count("pk"),
        open=Count("pk", filter=Q(status__in=OPEN_STATUSES)),
        lost=Count("pk", filter=Q(report_type=Report.ReportType.LOST)),
        found=Count("pk", filter=Q(report_type=Report.ReportType.FOUND)),
        lost_returned=Count("pk", filter=Q(report_type=Report.ReportType.LOST, status=Report.Status.RETURNED)),
    )
    match_stats = matches.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status__in=[Match.Status.SUGGESTED, Match.Status.UNDER_REVIEW])),
        confirmed=Count("pk", filter=Q(status__in=[Match.Status.CONFIRMED, Match.Status.CLOSED])),
        avg_score=Avg("score"),
    )
    claim_stats = claims.aggregate(
        pending=Count("pk", filter=Q(status__in=[Claim.Status.PENDING, Claim.Status.NEEDS_INFO])),
        approved=Count("pk", filter=Q(status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED])),
        rejected=Count("pk", filter=Q(status=Claim.Status.REJECTED)),
    )
    duration = ExpressionWrapper(F("handover_datetime") - F("claim__match__lost_report__created_at"),
                                 output_field=DurationField())
    handover_stats = handovers.aggregate(count=Count("pk"), avg_duration=Avg(duration))

    lost = report_stats["lost"]
    recovery_rate = round(report_stats["lost_returned"] * 100 / lost, 1) if lost else 0.0
    avg_duration = handover_stats["avg_duration"]
    avg_hours = round(avg_duration.total_seconds() / 3600, 1) if avg_duration else None
    return {
        "reports": report_stats,
        "matches": match_stats,
        "claims": claim_stats,
        "handovers": handover_stats["count"],
        "recovery_rate": recovery_rate,
        "avg_recovery_hours": avg_hours,
        "avg_recovery_days": round(avg_hours / 24, 1) if avg_hours is not None else None,
    }


def top_categories(organization, since=None, limit=6):
    reports = Report.objects.filter(organization=organization)
    if since is not None:
        reports = reports.filter(created_at__gte=since)
    return list(
        reports.values("category__name", "category__icon")
        .annotate(total=Count("pk"),
                  lost=Count("pk", filter=Q(report_type="LOST")),
                  found=Count("pk", filter=Q(report_type="FOUND")))
        .order_by("-total", "category__name")[:limit]
    )


def location_distribution(organization, since=None, limit=8):
    reports = Report.objects.filter(organization=organization, location__isnull=False)
    if since is not None:
        reports = reports.filter(created_at__gte=since)
    return list(reports.values("location__name").annotate(total=Count("pk")).order_by("-total")[:limit])


def status_distribution(organization, since=None):
    reports = Report.objects.filter(organization=organization)
    if since is not None:
        reports = reports.filter(created_at__gte=since)
    counts = dict(reports.values_list("status").annotate(total=Count("pk")))
    return [{"status": value, "label": label, "total": counts.get(value, 0)} for value, label in Report.Status.choices]


def reports_trend(organization, days: int = 30) -> dict:
    """Daily LOST/FOUND counts for the last `days` days (missing days filled with 0)."""
    days = max(7, min(days or 365, 365))
    start = timezone.localdate() - timedelta(days=days - 1)
    rows = (
        Report.objects.filter(organization=organization, created_at__date__gte=start)
        .annotate(day=TruncDate("created_at"))
        .values("day", "report_type")
        .annotate(total=Count("pk"))
    )
    by_day = {}
    for row in rows:
        by_day.setdefault(row["day"], {})[row["report_type"]] = row["total"]
    labels, lost, found = [], [], []
    for offset in range(days):
        day = start + timedelta(days=offset)
        labels.append(day.strftime("%m/%d"))
        lost.append(by_day.get(day, {}).get("LOST", 0))
        found.append(by_day.get(day, {}).get("FOUND", 0))
    return {"labels": labels, "lost": lost, "found": found}


def matches_needing_review(organization, limit=5):
    """Top open matches ordered by score then age — the academy's 'filter, order, limit' example."""
    return (
        Match.objects.filter(organization=organization,
                             status__in=[Match.Status.SUGGESTED, Match.Status.UNDER_REVIEW])
        .select_related("lost_report__category", "found_report__category")
        .prefetch_related("lost_report__images", "found_report__images")
        .order_by("-score", "created_at")[:limit]
    )
