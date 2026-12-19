import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import Membership
from accounts.testing import make_org, make_report, make_user
from reports.models import Category, Location, Report, ReportImage

MEDIA = tempfile.mkdtemp(prefix="trace-test-media-")


def png_upload(name="item.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "black").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def report_payload(org, **overrides):
    data = {
        "report_type": "LOST", "title": "حقيبة ظهر سوداء", "category": Category.objects.get(organization=org, name="حقائب").pk,
        "description": "حقيبة سوداء فيها لابتوب", "color": "BLACK", "brand": "Samsonite",
        "location": Location.objects.get(organization=org, name="المكتبة").pk, "location_details": "",
        "event_datetime": (timezone.localtime() - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
        "distinguishing_marks": "", "private_details": "بطاقة باسمي",
    }
    data.update(overrides)
    return data


@override_settings(APP_MEDIA_ROOTS={app: f"{MEDIA}/{app}" for app in ("accounts", "reports", "matching")})
class ReportCrudTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.org = make_org()
        self.member = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)

    def test_member_creates_report_scoped_to_active_org(self):
        other = make_org()
        self.client.force_login(self.member)
        # A forged organization field is ignored: the server uses the active organization.
        response = self.client.post(reverse("reports:create"), report_payload(self.org, organization=other.pk,
                                                                              images=[png_upload()]))
        report = Report.objects.get(title="حقيبة ظهر سوداء")
        self.assertRedirects(response, reverse("reports:success", args=[report.pk]), fetch_redirect_response=False)
        self.assertEqual(report.organization, self.org)
        self.assertEqual(report.reporter, self.member)
        self.assertEqual(report.images.count(), 1)
        self.assertTrue(report.reference_number.startswith("TR-"))

    def test_rejects_category_from_another_org(self):
        other = make_org()
        self.client.force_login(self.member)
        foreign_category = Category.objects.get(organization=other, name="حقائب").pk
        self.client.post(reverse("reports:create"), report_payload(self.org, category=foreign_category))
        self.assertFalse(Report.objects.exists())

    def test_rejects_future_date(self):
        self.client.force_login(self.member)
        future = (timezone.localtime() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("reports:create"), report_payload(self.org, event_datetime=future))
        self.assertFalse(Report.objects.exists())

    def test_rejects_non_image_upload(self):
        self.client.force_login(self.member)
        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        self.client.post(reverse("reports:create"), report_payload(self.org, images=[fake]))
        self.assertFalse(Report.objects.exists())

    def test_member_sees_only_own_reports(self):
        mine = make_report(self.org, self.member, title="لي")
        other_member = make_user(org=self.org)
        theirs = make_report(self.org, other_member, title="لغيري")
        self.client.force_login(self.member)
        response = self.client.get(reverse("reports:list"))
        self.assertContains(response, mine.reference_number)
        self.assertNotContains(response, theirs.reference_number)
        self.assertEqual(self.client.get(reverse("reports:detail", args=[theirs.pk])).status_code, 404)

    def test_other_organization_report_is_404(self):
        other = make_org()
        outsider_report = make_report(other, make_user(org=other))
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("reports:detail", args=[outsider_report.pk])).status_code, 404)

    def test_private_details_hidden_from_other_staff_but_not_reviewer(self):
        report = make_report(self.org, self.staff, Report.ReportType.FOUND, private_details="سر التحقق")
        reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)
        other_staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.client.force_login(other_staff)
        self.assertNotContains(self.client.get(reverse("reports:detail", args=[report.pk])), "سر التحقق")
        self.client.force_login(reviewer)
        self.assertContains(self.client.get(reverse("reports:detail", args=[report.pk])), "سر التحقق")

    def test_owner_can_edit_and_other_member_cannot(self):
        report = make_report(self.org, self.member)
        intruder = make_user(org=self.org)
        self.client.force_login(intruder)
        self.assertIn(self.client.get(reverse("reports:update", args=[report.pk])).status_code, (403, 404))
        self.client.force_login(self.member)
        payload = report_payload(self.org, title="حقيبة ظهر سوداء محدثة")
        self.client.post(reverse("reports:update", args=[report.pk]), payload)
        report.refresh_from_db()
        self.assertEqual(report.title, "حقيبة ظهر سوداء محدثة")
        self.assertEqual(report.report_type, "LOST")

    def test_delete_requires_post_and_confirmation(self):
        report = make_report(self.org, self.member)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("reports:delete", args=[report.pk])).status_code, 200)
        self.assertTrue(Report.objects.filter(pk=report.pk).exists())
        self.client.post(reverse("reports:delete", args=[report.pk]))
        self.assertFalse(Report.objects.filter(pk=report.pk).exists())

    def test_filters_and_search(self):
        make_report(self.org, self.staff, title="هاتف سامسونج", category="هواتف", color="BLUE")
        make_report(self.org, self.staff, title="حقيبة حمراء", color="RED")
        self.client.force_login(self.staff)
        response = self.client.get(reverse("reports:list"), {"q": "سامسونج"})
        self.assertContains(response, "هاتف سامسونج")
        self.assertNotContains(response, "حقيبة حمراء")
        response = self.client.get(reverse("reports:list"), {"color": "RED"})
        self.assertContains(response, "حقيبة حمراء")
        self.assertNotContains(response, "هاتف سامسونج")

    def test_image_is_protected(self):
        report = make_report(self.org, self.member)
        image = ReportImage.objects.create(report=report, image=png_upload())
        # Stored in the reports app's own private folder (APP_MEDIA_ROOTS["reports"]), never under static/.
        from pathlib import Path
        from django.conf import settings
        self.assertTrue(Path(image.image.path).is_relative_to(Path(settings.APP_MEDIA_ROOTS["reports"]).resolve()))
        self.assertEqual(self.client.get(image.get_absolute_url()).status_code, 302)  # anonymous → login
        stranger = make_user(org=self.org)
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(image.get_absolute_url()).status_code, 404)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(image.get_absolute_url()).status_code, 200)


class InventoryAndSettingsTests(TestCase):
    def setUp(self):
        self.org = make_org()
        self.member = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.admin = make_user(org=self.org, role=Membership.Role.ADMIN)

    def test_inventory_is_team_only(self):
        make_report(self.org, self.staff, Report.ReportType.FOUND, storage_location="رف 3")
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("reports:inventory")).status_code, 403)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("reports:inventory")), "رف 3")

    def test_qr_label_renders_svg(self):
        found = make_report(self.org, self.staff, Report.ReportType.FOUND)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("reports:qr", args=[found.pk]), {"download": 1})
        self.assertEqual(response["Content-Type"], "image/svg+xml")
        self.assertNotIn(b"private", response.content)

    def test_only_admin_manages_categories(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("reports:category_create")).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(reverse("reports:category_create"), {"name": "مظلات", "kind": "OTHER", "icon": "umbrella",
                                                             "is_active": "on"})
        self.assertTrue(Category.objects.filter(organization=self.org, name="مظلات").exists())

    def test_used_category_is_deactivated_not_deleted(self):
        report = make_report(self.org, self.member)
        self.client.force_login(self.admin)
        self.client.post(reverse("reports:category_delete", args=[report.category.pk]))
        report.category.refresh_from_db()
        self.assertFalse(report.category.is_active)

    def test_status_transitions_are_enforced(self):
        report = make_report(self.org, self.member)
        report.transition_to(Report.Status.UNDER_REVIEW)
        with self.assertRaises(Exception):
            report.transition_to(Report.Status.RETURNED)


@override_settings(APP_MEDIA_ROOTS={app: f"{MEDIA}/{app}" for app in ("accounts", "reports", "matching")})
class FoundReportPermissionTests(TestCase):
    """Members report only what they LOST; FOUND items are registered by the team (admins & staff)."""

    def setUp(self):
        self.org = make_org()
        self.member = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.admin = make_user(org=self.org, role=Membership.Role.ADMIN)
        self.reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)

    def test_role_groups_grant_found_reports_to_admin_and_staff_only(self):
        from django.contrib.auth.models import Group
        from accounts.roles import ROLE_GROUP_NAMES
        def has(role):
            return Group.objects.get(name=ROLE_GROUP_NAMES[role]).permissions.filter(codename="add_found_report").exists()
        self.assertTrue(has(Membership.Role.ADMIN))
        self.assertTrue(has(Membership.Role.STAFF))
        self.assertFalse(has(Membership.Role.MEMBER))
        self.assertFalse(has(Membership.Role.REVIEWER))

    def test_member_form_is_lost_only_and_skips_the_type_step(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("reports:create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<input type="hidden" name="report_type" value="LOST">', html=True)
        self.assertNotContains(response, 'value="FOUND"')
        self.assertNotContains(response, "ما نوع البلاغ؟")
        self.assertContains(response, "1. التفاصيل")

    def test_member_can_create_lost_report(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse("reports:create"), report_payload(self.org))
        report = Report.objects.get()
        self.assertRedirects(response, reverse("reports:success", args=[report.pk]), fetch_redirect_response=False)
        self.assertEqual(report.report_type, Report.ReportType.LOST)

    def test_member_direct_link_to_found_form_is_forbidden(self):
        self.client.force_login(self.member)
        for value in ("FOUND", "found"):
            self.assertEqual(self.client.get(reverse("reports:create"), {"type": value}).status_code, 403)

    def test_member_forged_found_post_is_forbidden(self):
        self.client.force_login(self.member)
        for value in ("FOUND", "found"):
            response = self.client.post(reverse("reports:create"), report_payload(self.org, report_type=value))
            self.assertEqual(response.status_code, 403)
        self.assertFalse(Report.objects.exists())

    def test_member_form_rejects_found_even_without_the_view_guard(self):
        from reports.forms import ReportForm
        form = ReportForm(report_payload(self.org, report_type="FOUND"), organization=self.org)
        self.assertFalse(form.is_valid())
        self.assertIn("report_type", form.errors)

    def test_member_cannot_turn_lost_report_into_found(self):
        report = make_report(self.org, self.member)
        self.client.force_login(self.member)
        self.client.post(reverse("reports:update", args=[report.pk]),
                         report_payload(self.org, report_type="FOUND", title="محاولة تحويل"))
        report.refresh_from_db()
        self.assertEqual(report.report_type, Report.ReportType.LOST)

    def test_permission_alone_does_not_bypass_the_member_role(self):
        from django.contrib.auth.models import Permission
        self.member.user_permissions.add(Permission.objects.get(codename="add_found_report"))
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse("reports:create"),
                                          report_payload(self.org, report_type="FOUND")).status_code, 403)
        self.assertFalse(Report.objects.exists())

    def test_reviewer_cannot_create_reports(self):
        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.post(reverse("reports:create"),
                                          report_payload(self.org, report_type="FOUND")).status_code, 403)

    def test_staff_and_admin_create_found_reports(self):
        for user in (self.staff, self.admin):
            self.client.force_login(user)
            response = self.client.get(reverse("reports:create"), {"type": "FOUND"})
            self.assertContains(response, 'value="FOUND"')
            self.assertContains(response, "ما نوع البلاغ؟")
            self.client.post(reverse("reports:create"), report_payload(self.org, report_type="FOUND",
                                                                       title=f"موجود {user.username}"))
            self.assertEqual(Report.objects.get(title=f"موجود {user.username}").report_type, Report.ReportType.FOUND)

    def test_member_dashboard_has_no_found_action(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertNotContains(response, "type=FOUND")
        self.assertNotContains(response, "عثرت على شيء")
        self.assertContains(response, "type=LOST")
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "type=FOUND")
