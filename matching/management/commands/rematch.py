"""Re-run the matching engine for open reports (e.g. after tuning engine/config.py)."""
from django.core.management.base import BaseCommand

from matching.services import generate_matches_for_report
from reports.models import Report


class Command(BaseCommand):
    help = "إعادة تشغيل محرك المطابقة على البلاغات المفتوحة. القرارات البشرية لا تتغير."

    def add_arguments(self, parser):
        parser.add_argument("--organization", help="slug مؤسسة واحدة فقط (اختياري)")

    def handle(self, *args, **options):
        reports = Report.objects.exclude(status__in=Report.TERMINAL_STATUSES).filter(report_type=Report.ReportType.LOST)
        if options.get("organization"):
            reports = reports.filter(organization__slug=options["organization"])
        created = updated = removed = 0
        for report_id in reports.values_list("pk", flat=True):
            summary = generate_matches_for_report(report_id, notify_users=False)
            created, updated, removed = created + summary.created, updated + summary.updated, removed + summary.removed
        self.stdout.write(self.style.SUCCESS(
            f"بلاغات: {reports.count()} — جديدة: {created}، محدثة: {updated}، محذوفة (اقتراحات لم تعد مؤهلة): {removed}"))
