from datetime import datetime, timedelta, timezone as dt_timezone

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from accounts.testing import make_org, make_report, make_user
from matching.engine import config
from matching.engine.location import Place, haversine_km, location_similarity
from matching.engine.normalization import normalize_text, token_set
from matching.engine.scoring import IncompatiblePair, ReportFeatures, check_candidate, score_pair
from matching.engine.similarity import (
    brand_similarity, color_similarity, date_similarity, description_similarity, jaccard,
)
from matching.models import ActivityLog, Claim, Handover, Match, Notification
from matching.services import (
    VERIFICATION_CHECKLIST, WorkflowError, confirm_match, decide_claim, generate_matches_for_report,
    record_handover, reject_match, submit_claim,
)
from reports.models import Report

T0 = datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc)
ALL_CHECKS = {key: True for key in VERIFICATION_CHECKLIST}


def features(report_type="LOST", **kw):
    base = dict(report_id=1 if report_type == "LOST" else 2, organization_id=1, report_type=report_type, status="OPEN",
                category_id=10, category_kind="BAGS", title="حقيبة ظهر سوداء", description="فيها لابتوب وشاحن",
                color="BLACK", brand="Samsonite", place=Place(5, "A", "1", 24.724, 46.627),
                event_datetime=T0 if report_type == "LOST" else T0 + timedelta(hours=3))
    base.update(kw)
    return ReportFeatures(**base)


# ---------------------------------------------------------------------------
# Pure engine (no database)
# ---------------------------------------------------------------------------
class NormalizationTests(SimpleTestCase):
    def test_arabic_letter_variants_and_diacritics(self):
        self.assertEqual(normalize_text("أَحْمَد"), normalize_text("احمد"))
        self.assertEqual(normalize_text("حقيبةٌ"), normalize_text("حقيبه"))
        self.assertEqual(normalize_text("إيفون"), normalize_text("ايفون"))
        self.assertEqual(normalize_text("مستشفى"), normalize_text("مستشفي"))
        self.assertEqual(normalize_text("حـــقيبة"), normalize_text("حقيبة"))

    def test_synonyms_and_prefixes_bridge_dialect_and_english(self):
        self.assertTrue({"حقيبه"} <= token_set("الشنطة") or token_set("شنطة") & token_set("حقيبة"))
        self.assertTrue(token_set("جوال") & token_set("هاتف"))
        self.assertTrue(token_set("black backpack") & token_set("حقيبة سوداء"))

    def test_empty_input(self):
        self.assertEqual(normalize_text(None), "")
        self.assertEqual(token_set(""), set())


class SimilarityTests(SimpleTestCase):
    def test_jaccard(self):
        self.assertEqual(jaccard({"a", "b"}, {"a", "b"}), 1.0)
        self.assertEqual(jaccard({"a"}, {"b"}), 0.0)
        self.assertAlmostEqual(jaccard({"a", "b"}, {"b", "c"}), 1 / 3)

    def test_color_states(self):
        self.assertEqual(color_similarity("BLACK", "BLACK").state, "match")
        self.assertEqual(color_similarity("NAVY", "BLUE").state, "partial")
        self.assertEqual(color_similarity("RED", "GREEN").state, "conflict")
        self.assertEqual(color_similarity("", "RED").state, "missing")

    def test_missing_is_neutral_not_conflict(self):
        missing_score = color_similarity("", "RED").score
        conflict_score = color_similarity("BLACK", "RED").score
        self.assertEqual(missing_score, config.MISSING_FACTOR_SCORE)
        self.assertGreater(missing_score, conflict_score)

    def test_brand_aliases(self):
        self.assertEqual(brand_similarity("آبل", "Apple").state, "match")
        self.assertEqual(brand_similarity("سامسونج", "Samsung").state, "match")
        self.assertEqual(brand_similarity("", "Sony").state, "missing")

    def test_date_decay(self):
        near = date_similarity(T0, T0 + timedelta(hours=2)).score
        far = date_similarity(T0, T0 + timedelta(days=12)).score
        self.assertGreater(near, far)

    def test_description_uses_tokens_and_sequence(self):
        same = description_similarity("حقيبة ظهر سوداء فيها لابتوب", "شنطة ظهر سودا بداخلها لابتوب").score
        different = description_similarity("حقيبة ظهر سوداء فيها لابتوب", "خاتم ذهبي صغير").score
        self.assertGreater(same, different)

    def test_haversine(self):
        self.assertAlmostEqual(haversine_km(24.7136, 46.6753, 21.4858, 39.1925), 846, delta=15)  # Riyadh → Jeddah
        self.assertEqual(haversine_km(1, 1, 1, 1), 0)

    def test_location_states(self):
        a = Place(1, "A", "1", 24.7240, 46.6270)
        self.assertEqual(location_similarity(a, a).state, "match")
        near = Place(2, "B", "0", 24.7229, 46.6278)
        far = Place(3, "Z", "", 24.80, 46.80)
        self.assertGreater(location_similarity(a, near).score, location_similarity(a, far).score)
        self.assertEqual(location_similarity(a, None).state, "missing")


class ScoringTests(SimpleTestCase):
    def test_weights_sum_to_100_percent(self):
        self.assertAlmostEqual(sum(config.WEIGHTS.values()), 1.0)
        self.assertEqual({k: round(v * 100) for k, v in config.WEIGHTS.items()},
                         {"category": 25, "color": 15, "location": 20, "date": 15, "brand": 10, "description": 15})

    def test_strong_pair_is_high(self):
        result = score_pair(features("LOST"), features("FOUND"))
        self.assertGreaterEqual(result.score, config.LEVEL_HIGH)
        self.assertEqual(result.level, "high")
        self.assertEqual(result.data_completeness, 100)

    def test_conflicts_lower_score_more_than_missing_data(self):
        missing = score_pair(features("LOST", color="", brand=""), features("FOUND"))
        conflict = score_pair(features("LOST", color="RED", brand="Nike"), features("FOUND"))
        self.assertGreater(missing.score, conflict.score)
        self.assertLess(missing.data_completeness, 100)

    def test_breakdown_is_explainable(self):
        breakdown = score_pair(features("LOST"), features("FOUND")).breakdown()
        self.assertEqual(set(breakdown["factors"]), set(config.WEIGHTS))
        for factor in breakdown["factors"].values():
            self.assertIn(factor["state"], {"match", "partial", "conflict", "missing"})
            self.assertTrue(factor["detail"])

    def test_private_details_never_reach_the_engine(self):
        self.assertNotIn("private_details", ReportFeatures.__dataclass_fields__)

    def test_hard_filters(self):
        with self.assertRaises(IncompatiblePair):
            check_candidate(features("LOST"), features("FOUND", organization_id=2))
        with self.assertRaises(IncompatiblePair):
            check_candidate(features("LOST"), features("FOUND", category_kind="KEYS"))
        with self.assertRaises(IncompatiblePair):  # found long before it was lost
            check_candidate(features("LOST"), features("FOUND", event_datetime=T0 - timedelta(days=5)))
        with self.assertRaises(IncompatiblePair):
            check_candidate(features("LOST"), features("FOUND", status="RETURNED"))

    def test_levels(self):
        self.assertEqual(config.level_for_score(90), "high")
        self.assertEqual(config.level_for_score(70), "probable")
        self.assertEqual(config.level_for_score(50), "low")
        self.assertEqual(config.level_for_score(20), "none")


# ---------------------------------------------------------------------------
# Matching against the database
# ---------------------------------------------------------------------------
class GenerateMatchesTests(TestCase):
    def setUp(self):
        self.org = make_org()
        self.member = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)
        self.lost = make_report(self.org, self.member, hours_ago=10)
        self.found = make_report(self.org, self.staff, Report.ReportType.FOUND, hours_ago=8,
                                 title="شنطة ظهر سودا", description="شنطة سوداء بداخلها لابتوب")

    def test_creates_single_match_with_breakdown_and_notifies(self):
        summary = generate_matches_for_report(self.found.pk)
        self.assertEqual(summary.created, 1)
        match = Match.objects.get()
        self.assertEqual((match.lost_report, match.found_report), (self.lost, self.found))
        self.assertIn("factors", match.score_breakdown)
        self.assertTrue(Notification.objects.filter(recipient=self.member).exists())
        self.assertTrue(ActivityLog.objects.filter(action=ActivityLog.Action.MATCH_FOUND).exists())

    def test_rerun_never_duplicates(self):
        generate_matches_for_report(self.found.pk)
        generate_matches_for_report(self.found.pk)
        generate_matches_for_report(self.lost.pk)
        self.assertEqual(Match.objects.count(), 1)

    def test_human_decision_is_preserved_on_rerun(self):
        generate_matches_for_report(self.found.pk)
        match = Match.objects.get()
        reject_match(match, self.reviewer, "ليست نفس الحقيبة")
        generate_matches_for_report(self.found.pk)
        match.refresh_from_db()
        self.assertEqual(match.status, Match.Status.REJECTED)

    def test_never_matches_across_organizations(self):
        other = make_org()
        make_report(other, make_user(org=other), Report.ReportType.FOUND, hours_ago=8)
        generate_matches_for_report(self.lost.pk)
        self.assertEqual(Match.objects.filter(organization=other).count(), 0)
        self.assertTrue(all(m.found_report.organization == self.org for m in Match.objects.all()))

    def test_unrelated_reports_do_not_match(self):
        Match.objects.all().delete()
        keys = make_report(self.org, self.member, title="محفظة حمراء", category="محافظ", color="RED", brand="",
                           description="محفظة نسائية حمراء صغيرة", location="فرع بعيد", hours_ago=20)
        generate_matches_for_report(keys.pk)
        best = Match.objects.filter(lost_report=keys).order_by("-score").first()
        self.assertTrue(best is None or float(best.score) < config.LEVEL_PROBABLE)

    def test_stale_suggestion_is_removed_when_report_changes(self):
        generate_matches_for_report(self.found.pk)
        self.found.category = self.org.categories.get(name="هواتف")
        self.found.title, self.found.description, self.found.color = "هاتف", "جوال", "WHITE"
        self.found.save()
        generate_matches_for_report(self.found.pk)
        self.assertFalse(Match.objects.filter(status=Match.Status.SUGGESTED).exists())


class ClaimWorkflowTests(TestCase):
    def setUp(self):
        self.org = make_org()
        self.owner = make_user(org=self.org)
        self.other = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)
        self.lost = make_report(self.org, self.owner, hours_ago=10)
        self.found = make_report(self.org, self.staff, Report.ReportType.FOUND, hours_ago=8)
        generate_matches_for_report(self.found.pk, notify_users=False)
        self.match = Match.objects.get(lost_report=self.lost, found_report=self.found)

    def claim(self, user=None):
        return submit_claim(self.match, claimant=user or self.owner,
                            ownership_description="وصف تفصيلي لعلامة مميزة لا تظهر في الصور")

    def test_submit_claim_moves_reports_to_review(self):
        claim = self.claim()
        self.assertEqual(claim.status, Claim.Status.PENDING)
        self.lost.refresh_from_db()
        self.assertEqual(self.lost.status, Report.Status.UNDER_REVIEW)

    def test_duplicate_open_claim_is_rejected(self):
        self.claim()
        with self.assertRaises(WorkflowError):
            self.claim()

    def test_approval_requires_full_checklist(self):
        claim = self.claim()
        with self.assertRaises(WorkflowError):
            decide_claim(claim, self.reviewer, "approve", "", {**ALL_CHECKS, "identity_confirmed": False})
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.PENDING)

    def test_approve_then_handover_is_atomic_and_final(self):
        claim = decide_claim(self.claim(), self.reviewer, "approve", "مطابق", ALL_CHECKS)
        self.assertEqual(claim.status, Claim.Status.APPROVED)
        self.assertTrue(claim.verification.is_approved)
        record_handover(claim, self.staff, recipient_name="المالك", identity_checked=True)
        claim.refresh_from_db()
        self.lost.refresh_from_db()
        self.found.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.COMPLETED)
        self.assertEqual((self.lost.status, self.found.status), (Report.Status.RETURNED, Report.Status.RETURNED))
        with self.assertRaises(WorkflowError):
            record_handover(claim, self.staff, recipient_name="مرة ثانية", identity_checked=True)
        self.assertEqual(Handover.objects.count(), 1)

    def test_handover_needs_approved_verified_claim(self):
        claim = self.claim()
        with self.assertRaises(WorkflowError):
            record_handover(claim, self.staff, recipient_name="x", identity_checked=True)

    def test_handover_requires_identity_check(self):
        claim = decide_claim(self.claim(), self.reviewer, "approve", "", ALL_CHECKS)
        with self.assertRaises(WorkflowError):
            record_handover(claim, self.staff, recipient_name="x", identity_checked=False)

    def test_only_one_approved_claim_per_found_item(self):
        lost2 = make_report(self.org, self.other, hours_ago=9)
        generate_matches_for_report(lost2.pk, notify_users=False)
        match2 = Match.objects.get(lost_report=lost2, found_report=self.found)
        decide_claim(self.claim(), self.reviewer, "approve", "", ALL_CHECKS)
        competing = submit_claim(match2, claimant=self.other, ownership_description="أنا المالك الحقيقي لهذه الحقيبة")
        with self.assertRaises(WorkflowError):
            decide_claim(competing, self.reviewer, "approve", "", ALL_CHECKS)

    def test_handover_closes_competing_claims(self):
        lost2 = make_report(self.org, self.other, hours_ago=9)
        generate_matches_for_report(lost2.pk, notify_users=False)
        match2 = Match.objects.get(lost_report=lost2, found_report=self.found)
        competing = submit_claim(match2, claimant=self.other, ownership_description="أنا المالك الحقيقي لهذه الحقيبة")
        approved = decide_claim(self.claim(), self.reviewer, "approve", "", ALL_CHECKS)
        record_handover(approved, self.staff, recipient_name="المالك", identity_checked=True)
        competing.refresh_from_db()
        self.assertEqual(competing.status, Claim.Status.REJECTED)

    def test_reject_reopens_reports(self):
        confirm_match(self.match, self.reviewer)
        reject_match(self.match, self.reviewer, "اختلاف في العلامات")
        self.lost.refresh_from_db()
        self.assertEqual(self.lost.status, Report.Status.OPEN)


class MatchingViewPermissionTests(TestCase):
    def setUp(self):
        self.org = make_org()
        self.owner = make_user(org=self.org)
        self.stranger = make_user(org=self.org)
        self.staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)
        self.lost = make_report(self.org, self.owner, hours_ago=10)
        self.found = make_report(self.org, self.staff, Report.ReportType.FOUND, hours_ago=8,
                                 private_details="سر العنصر الموجود", title="شنطة ظهر سوداء مميزة")
        generate_matches_for_report(self.found.pk, notify_users=False)
        self.match = Match.objects.get()

    def test_owner_sees_compare_without_found_item_details(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.match.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "شنطة ظهر سوداء مميزة")
        self.assertNotContains(response, "سر العنصر الموجود")

    def test_other_member_cannot_see_match(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.match.get_absolute_url()).status_code, 404)

    def test_member_cannot_review_match(self):
        self.client.force_login(self.owner)
        url = reverse("matching:action", args=[self.match.pk, "confirm"])
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_staff_cannot_confirm_but_reviewer_can(self):
        url = reverse("matching:action", args=[self.match.pk, "confirm"])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.reviewer)
        self.client.post(url)
        self.match.refresh_from_db()
        self.assertEqual(self.match.status, Match.Status.CONFIRMED)

    def test_reject_requires_reason(self):
        self.client.force_login(self.reviewer)
        self.client.post(reverse("matching:action", args=[self.match.pk, "reject"]), {"note": ""})
        self.match.refresh_from_db()
        self.assertNotEqual(self.match.status, Match.Status.REJECTED)

    def test_claim_flow_through_views(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("matching:claim_create", args=[self.match.pk]), {
            "ownership_description": "في الجيب الأمامي بطاقة مكتبة باسمي", "hidden_details": "شاحن أبيض"})
        claim = Claim.objects.get()
        self.assertEqual(claim.claimant, self.owner)
        # The member cannot decide their own claim.
        self.assertEqual(self.client.post(reverse("matching:claim_decide", args=[claim.pk]),
                                          {"decision": "approve"}).status_code, 403)
        self.client.force_login(self.reviewer)
        data = {"decision": "approve", "notes": "ok", **{f"check_{k}": "on" for k in VERIFICATION_CHECKLIST}}
        self.client.post(reverse("matching:claim_decide", args=[claim.pk]), data)
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.APPROVED)
        self.client.force_login(self.staff)
        self.client.post(reverse("matching:handover_create", args=[claim.pk]), {
            "recipient_name": "المالك", "identity_checked": "on",
            "handover_datetime": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "notes": ""})
        self.assertTrue(Handover.objects.filter(claim=claim).exists())

    def test_analytics_is_team_only_and_export_has_no_private_data(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("matching:analytics")).status_code, 403)
        admin = make_user(org=self.org, role=Membership.Role.ADMIN)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("matching:analytics")).status_code, 200)
        csv = self.client.get(reverse("matching:analytics_export")).content.decode("utf-8")
        self.assertIn(self.found.reference_number, csv)
        self.assertNotIn("سر العنصر الموجود", csv)

    def test_activity_log_is_team_only(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("matching:activity")).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("matching:activity")).status_code, 200)

    def test_notifications_are_private(self):
        note = Notification.objects.create(recipient=self.owner, organization=self.org, title="t", message="m")
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(reverse("matching:notification_read", args=[note.pk])).status_code, 404)
