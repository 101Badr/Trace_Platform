"""Create a realistic, clearly-labelled demo dataset.

    python manage.py seed_demo            # create demo data if missing (idempotent)
    python manage.py seed_demo --reset    # delete ONLY demo organizations/users, then recreate

All demo organizations carry ``is_demo=True`` and every demo report ``is_demo=True`` so the UI
shows a "بيانات تجريبية" badge. Matches are produced by the real engine
(``generate_matches_for_report``) and workflow states by the real services — nothing is faked
directly in the database except back-dating ``created_at`` so the analytics trend is readable.

The demo password comes from the DEMO_PASSWORD environment variable and is never printed.
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.forms import DEFAULT_CATEGORIES
from accounts.models import Membership, Organization, UserProfile
from matching.models import ActivityLog, Match
from matching.services import (
    WorkflowError,
    confirm_match,
    decide_claim,
    generate_matches_for_report,
    log_activity,
    record_handover,
    start_review,
    submit_claim,
    VERIFICATION_CHECKLIST,
)
from reports.models import Category, Color, Location, Report, ReportImage

User = get_user_model()
ITEMS_DIR = Path(settings.BASE_DIR) / "main" / "static" / "main" / "images" / "items"

DEMO_USERS = [
    # username, first, last, email
    ("demo_admin", "نورة", "العتيبي", "admin@demo.trace.example"),
    ("demo_staff", "خالد", "الحربي", "staff@demo.trace.example"),
    ("demo_reviewer", "ريم", "القحطاني", "reviewer@demo.trace.example"),
    ("demo_member", "سارة", "الشهري", "member@demo.trace.example"),
    ("demo_member2", "عبدالله", "الدوسري", "member2@demo.trace.example"),
]

# Fictional organizations (no real institution is represented).
ORGANIZATIONS = [
    {
        "slug": "demo-ufuq-university", "name": "جامعة الأفق (تجريبية)", "type": Organization.OrganizationType.UNIVERSITY,
        "center": (24.7240, 46.6270),
        "locations": [
            # name, building, floor, dlat, dlon, map_x, map_y, storage
            ("المكتبة المركزية", "مبنى المكتبة", "الأرضي", 0.0000, 0.0000, 22, 30, False),
            ("قاعة المحاضرات 3", "مبنى العلوم", "الأول", 0.0009, 0.0006, 55, 18, False),
            ("مطعم الطلاب", "مركز الخدمات", "الأرضي", -0.0011, 0.0008, 82, 70, False),
            ("مواقف السيارات الشرقية", "", "", 0.0030, 0.0040, 88, 22, False),
            ("الصالة الرياضية", "المجمع الرياضي", "الأرضي", -0.0045, -0.0020, 30, 78, False),
            ("مكتب المفقودات", "مركز الخدمات", "الأرضي", -0.0010, 0.0007, 66, 62, True),
        ],
        "members": {"demo_admin": "ADMIN", "demo_staff": "STAFF", "demo_reviewer": "REVIEWER",
                    "demo_member": "MEMBER", "demo_member2": "MEMBER"},
        "primary": True,
    },
    {
        "slug": "demo-waha-hotel", "name": "فندق الواحة (تجريبي)", "type": Organization.OrganizationType.HOTEL,
        "center": (21.5433, 39.1728),
        "locations": [
            ("الاستقبال", "المبنى الرئيسي", "الأرضي", 0, 0, 30, 40, False),
            ("المطعم", "المبنى الرئيسي", "الأول", 0.0002, 0.0001, 60, 25, False),
            ("المسبح", "", "", -0.0004, 0.0003, 78, 70, False),
            ("مكتب الأمانات", "المبنى الرئيسي", "الأرضي", 0.0001, -0.0001, 20, 65, True),
        ],
        "members": {"demo_admin": "ADMIN", "demo_member": "MEMBER"},
    },
    {
        "slug": "demo-north-airport", "name": "مطار الشمال الدولي (تجريبي)", "type": Organization.OrganizationType.AIRPORT,
        "center": (26.4710, 49.7980),
        "locations": [
            ("صالة الوصول", "المبنى 1", "الأرضي", 0, 0, 25, 35, False),
            ("صالة المغادرة", "المبنى 1", "الأول", 0.0006, 0.0004, 50, 20, False),
            ("البوابة B2", "المبنى 1", "الأول", 0.0018, 0.0021, 80, 25, False),
            ("منطقة استلام الأمتعة", "المبنى 1", "الأرضي", -0.0004, 0.0005, 40, 72, False),
            ("مكتب المفقودات", "المبنى 1", "الأرضي", -0.0002, -0.0003, 15, 70, True),
        ],
        "members": {"demo_admin": "ADMIN", "demo_staff": "STAFF", "demo_reviewer": "REVIEWER", "demo_member": "MEMBER"},
    },
]


@dataclass
class Item:
    title: str
    category: str
    color: str
    brand: str
    description: str
    location: str
    image: str | None = None
    marks: str = ""
    private: str = ""
    details: str = ""


class Command(BaseCommand):
    help = "إنشاء بيانات تجريبية واقعية (مؤسسات، مستخدمون، بلاغات، تطابقات، مطالبات، تسليم)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="حذف بيانات العرض التجريبية فقط (is_demo) ثم إعادة إنشائها.")

    # ------------------------------------------------------------------
    def handle(self, *args, **options):
        password = os.environ.get("DEMO_PASSWORD", "")
        if len(password) < 8:
            raise CommandError("اضبط متغير البيئة DEMO_PASSWORD (8 أحرف على الأقل) في ملف .env قبل التشغيل.")
        self.rng = random.Random(2026)
        self.now = timezone.now()

        if options["reset"]:
            self._reset()

        users = self._users(password)
        for spec in ORGANIZATIONS:
            if Organization.objects.filter(slug=spec["slug"]).exists():
                self.stdout.write(f"• {spec['name']}: موجودة مسبقاً — تم التخطي (استخدم --reset لإعادة الإنشاء).")
                continue
            with transaction.atomic():
                org = self._organization(spec, users)
                if spec.get("primary"):
                    self._university_story(org, users)
                elif spec["type"] == Organization.OrganizationType.AIRPORT:
                    self._airport_story(org, users)
                else:
                    self._hotel_story(org, users)
                self._background_reports(org, users, count=14 if spec.get("primary") else 8)
            self.stdout.write(self.style.SUCCESS(f"✓ {org.name}: {org.reports.count()} بلاغ، {org.matches.count()} تطابق"))

        for username, *_ in DEMO_USERS:
            user = users[username]
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if profile.active_organization_id is None:
                first = Membership.objects.filter(user=user, is_active=True).order_by("pk").first()
                if first:
                    profile.active_organization = first.organization
                    profile.save(update_fields=["active_organization"])
        self.stdout.write(self.style.SUCCESS(
            "اكتملت البيانات التجريبية. الحسابات: " + "، ".join(u for u, *_ in DEMO_USERS)
            + " — كلمة المرور من DEMO_PASSWORD."))

    # ------------------------------------------------------------------
    def _reset(self):
        demo_orgs = Organization.objects.filter(is_demo=True)
        for org in demo_orgs:
            for image in ReportImage.objects.filter(report__organization=org):
                image.image.delete(save=False)
        # Handover rows PROTECT their reports/claims, so remove them first.
        from matching.models import Handover
        Handover.objects.filter(found_report__organization__in=demo_orgs).delete()
        Report.objects.filter(organization__in=demo_orgs).delete()
        count = demo_orgs.count()
        demo_orgs.delete()
        usernames = [u for u, *_ in DEMO_USERS]
        # Only delete demo users that are not members of any non-demo organization.
        removable = User.objects.filter(username__in=usernames).exclude(memberships__organization__is_demo=False)
        removed_users = removable.count()
        removable.delete()
        self.stdout.write(self.style.WARNING(f"حُذفت {count} مؤسسة تجريبية و{removed_users} مستخدم تجريبي."))

    def _users(self, password):
        users = {}
        for username, first, last, email in DEMO_USERS:
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": first, "last_name": last, "email": email})
            if created:
                user.set_password(password)
                user.save()
            users[username] = user
        return users

    def _organization(self, spec, users):
        org = Organization.objects.create(
            name=spec["name"], slug=spec["slug"], organization_type=spec["type"], is_demo=True,
            email=f"lostfound@{spec['slug']}.example", phone="0110000000", address="عنوان تجريبي",
        )
        Category.objects.bulk_create([Category(organization=org, name=n, kind=k, icon=i) for n, k, i in DEFAULT_CATEGORIES])
        lat, lon = spec["center"]
        Location.objects.bulk_create([
            Location(organization=org, name=name, building=building, floor=floor,
                     latitude=round(lat + dlat, 6), longitude=round(lon + dlon, 6),
                     map_x=mx, map_y=my, is_storage=storage)
            for name, building, floor, dlat, dlon, mx, my, storage in spec["locations"]
        ])
        for username, role in spec["members"].items():
            Membership.objects.create(user=users[username], organization=org, role=role)
        log_activity(org, ActivityLog.Action.SETTINGS_CHANGED, "إنشاء مؤسسة تجريبية عبر seed_demo",
                     user=users["demo_admin"])
        return org

    # ------------------------------------------------------------------
    def _report(self, org, reporter, kind, item: Item, hours_ago: float, *, run_engine=True, storage=False):
        category = Category.objects.get(organization=org, name=item.category)
        location = Location.objects.get(organization=org, name=item.location)
        event = self.now - timedelta(hours=hours_ago)
        report = Report(
            organization=org, reporter=reporter, report_type=kind, title=item.title, category=category,
            description=item.description, color=item.color, brand=item.brand, location=location,
            location_details=item.details, event_datetime=event, distinguishing_marks=item.marks,
            private_details=item.private, is_demo=True,
        )
        if kind == Report.ReportType.FOUND:
            store = Location.objects.filter(organization=org, is_storage=True).first()
            report.storage_location = f"{store.name} — رف {self.rng.randint(1, 9)}" if store else ""
            report.received_at = event + timedelta(hours=1)
        report.save()
        Report.objects.filter(pk=report.pk).update(created_at=event + timedelta(minutes=40))
        if item.image:
            path = ITEMS_DIR / item.image
            if path.exists():
                ReportImage.objects.create(report=report, image=ContentFile(path.read_bytes(), name=path.name))
        log_activity(org, ActivityLog.Action.REPORT_CREATED, f"بلاغ {report.get_report_type_display()}: {report.title}",
                     user=reporter, report=report)
        if run_engine:
            generate_matches_for_report(report.pk, actor=reporter, notify_users=True)
        return report

    def _match(self, lost, found):
        match = Match.objects.filter(lost_report=lost, found_report=found).first()
        if match is None:
            self.stdout.write(self.style.WARNING(f"  لم يقترح المحرك تطابقاً بين {lost.title} و{found.title}"))
        return match

    def _safe(self, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except WorkflowError as error:
            self.stdout.write(self.style.WARNING(f"  تخطي خطوة: {error}"))
            return None

    def _approve_and_handover(self, match, owner, reviewer, staff, *, handover: bool):
        claim = self._safe(submit_claim, match, claimant=owner,
                           ownership_description="أستطيع وصف علامة مميزة غير ظاهرة في الصور ومحتويات العنصر بدقة.",
                           hidden_details="تفاصيل سرية يعرفها المالك فقط (بيانات تجريبية).")
        if not claim:
            return None
        claim = self._safe(decide_claim, claim, reviewer, "approve", "تطابقت العلامات والمعلومات غير المنشورة.",
                           {key: True for key in VERIFICATION_CHECKLIST})
        if claim and handover:
            self._safe(record_handover, claim, staff, recipient_name=owner.get_full_name(), identity_checked=True,
                       notes="سُلّم من مكتب المفقودات بعد مطابقة الهوية.")
        return claim

    # ------------------------------------------------------------------
    def _university_story(self, org, u):
        LOST, FOUND = Report.ReportType.LOST, Report.ReportType.FOUND
        member, member2, staff, reviewer = u["demo_member"], u["demo_member2"], u["demo_staff"], u["demo_reviewer"]

        # 1) High-confidence suggestion waiting for review (black backpack).
        self._report(org, member, LOST, Item(
            "حقيبة ظهر سوداء", "حقائب", Color.BLACK, "Samsonite",
            "حقيبة ظهر سوداء فيها لابتوب وشاحن وكتاب إحصاء، عليها سلسلة مفاتيح صغيرة على شكل نجمة.",
            "المكتبة المركزية", "backpack-black-01.webp", marks="سلسلة مفاتيح على شكل نجمة",
            private="داخل الجيب الأمامي بطاقة مكتبة باسمي", details="الطاولات قرب النافذة"), 30)
        self._report(org, staff, FOUND, Item(
            "شنطة ظهر لونها أسود", "حقائب", Color.BLACK, "سامسونايت",
            "وُجدت شنطة ظهر سوداء على طاولة قرب النوافذ، بداخلها جهاز لابتوب وكتاب.",
            "المكتبة المركزية", "backpack-black-02.webp", marks="سلسلة معلقة صغيرة"), 26)

        # 2) Confirmed match with a pending ownership claim (phone).
        lost_phone = self._report(org, member2, LOST, Item(
            "هاتف آيفون أسود", "هواتف", Color.BLACK, "Apple",
            "آيفون 14 بغطاء جلدي أسود، على الشاشة لاصق حماية مكسور من الزاوية.",
            "قاعة المحاضرات 3", "smartphone.webp", marks="لاصق حماية مكسور من الزاوية العلوية",
            private="خلفية الشاشة صورة قطة رمادية"), 52)
        found_phone = self._report(org, staff, FOUND, Item(
            "جوال ايفون", "هواتف", Color.BLACK, "iPhone",
            "جوال آيفون بغطاء أسود وُجد تحت المقاعد بعد المحاضرة.", "قاعة المحاضرات 3", "smartphone.webp"), 47)
        match = self._match(lost_phone, found_phone)
        if match:
            self._safe(start_review, match, reviewer, "بدأ التحقق من التطابق")
            self._safe(confirm_match, match, reviewer, "الصفات الأساسية متطابقة")
            self._safe(submit_claim, match, claimant=member2,
                       ownership_description="الغطاء جلد أسود وفيه خدش عند الكاميرا، ولاصق الشاشة مكسور من الزاوية العلوية.",
                       hidden_details="خلفية الشاشة صورة قطة رمادية، وآخر رقمين من الرقم التسلسلي 7K.")

        # 3) Approved claim ready for handover (wallet).
        lost_wallet = self._report(org, member, LOST, Item(
            "محفظة جلد بنية", "محافظ", Color.BROWN, "",
            "محفظة جلد بنية صغيرة فيها بطاقة جامعية وبطاقة بنك.", "مطعم الطلاب", "wallet.webp",
            private="فيها صورة شخصية قديمة"), 120)
        found_wallet = self._report(org, staff, FOUND, Item(
            "محفظة جلدية", "محافظ", Color.BROWN, "",
            "محفظة جلدية بنية وُجدت على طاولة في المطعم.", "مطعم الطلاب", "wallet.webp"), 116)
        match = self._match(lost_wallet, found_wallet)
        if match:
            self._approve_and_handover(match, member, reviewer, staff, handover=False)

        # 4) Completed recovery (earbuds) — handed over.
        lost_buds = self._report(org, member2, LOST, Item(
            "سماعات لاسلكية سوداء", "سماعات", Color.BLACK, "Samsung",
            "سماعات Galaxy Buds سوداء داخل علبة شحن عليها خدش.", "الصالة الرياضية", "earbuds.webp"), 260)
        found_buds = self._report(org, staff, FOUND, Item(
            "علبة سماعات بلوتوث", "سماعات", Color.BLACK, "سامسونج",
            "علبة سماعات لاسلكية سوداء وُجدت في غرفة تبديل الملابس.", "الصالة الرياضية", "earbuds.webp"), 250)
        match = self._match(lost_buds, found_buds)
        if match:
            self._safe(confirm_match, match, reviewer, "تطابق قوي")
            self._approve_and_handover(match, member2, reviewer, staff, handover=True)

        # 5) Partial / probable match — same kind, different color nuance (watch).
        self._report(org, member, LOST, Item(
            "ساعة يد فضية", "ساعات", Color.SILVER, "Casio",
            "ساعة يد معدنية فضية بوجه أسود.", "مواقف السيارات الشرقية", "watch.webp"), 90)
        self._report(org, staff, FOUND, Item(
            "ساعة معدنية", "ساعات", Color.GREY, "",
            "ساعة بسوار معدني رمادي وجدها حارس المواقف.", "مكتب المفقودات", "watch.webp"), 70)

        # 6) Open items without a counterpart (inventory & open-report demo).
        self._report(org, member2, LOST, Item(
            "مفاتيح سيارة", "مفاتيح", Color.BLACK, "Hyundai",
            "مفتاح سيارة هيونداي مع ميدالية جلدية حمراء.", "مواقف السيارات الشرقية", "keys.webp"), 20)
        self._report(org, staff, FOUND, Item(
            "نظارة طبية", "نظارات", Color.BLACK, "",
            "نظارة طبية بإطار معدني رفيع داخل القاعة.", "قاعة المحاضرات 3", "glasses.webp"), 15)
        self._report(org, staff, FOUND, Item(
            "مظلة رمادية", "أخرى", Color.GREY, "",
            "مظلة كبيرة رمادية نُسيت عند مدخل الصالة الرياضية.", "الصالة الرياضية", "umbrella.webp"), 24 * 41)
        self._report(org, staff, FOUND, Item(
            "سماعة رأس لاسلكية", "سماعات", Color.BLACK, "Sony",
            "سماعة رأس كبيرة سوداء بدون علبة.", "المكتبة المركزية", "headphones.webp"), 24 * 6)

    def _airport_story(self, org, u):
        LOST, FOUND = Report.ReportType.LOST, Report.ReportType.FOUND
        self._report(org, u["demo_member"], LOST, Item(
            "حقيبة سفر كحلية", "حقائب", Color.NAVY, "American Tourister",
            "حقيبة سفر كحلية بعجلات وعليها ملصقات سفر ملونة.", "منطقة استلام الأمتعة", "suitcase-black.webp",
            marks="ملصقات سفر ملونة"), 10)
        self._report(org, u["demo_staff"], FOUND, Item(
            "شنطة سفر زرقاء داكنة", "حقائب", Color.BLUE, "",
            "حقيبة سفر بعجلات عليها ملصقات كثيرة، تُركت عند السير 3.", "منطقة استلام الأمتعة", "suitcase-black.webp"), 8)
        self._report(org, u["demo_staff"], FOUND, Item(
            "لابتوب رمادي", "أجهزة إلكترونية", Color.GREY, "Lenovo",
            "لابتوب رمادي داخل غطاء قماشي، وُجد عند البوابة.", "البوابة B2", "laptop.webp"), 36)

    def _hotel_story(self, org, u):
        LOST, FOUND = Report.ReportType.LOST, Report.ReportType.FOUND
        self._report(org, u["demo_member"], LOST, Item(
            "نظارة شمسية", "نظارات", Color.BLACK, "Ray-Ban",
            "نظارة شمسية سوداء في علبة جلدية.", "المسبح", None), 18)
        self._report(org, u["demo_admin"], FOUND, Item(
            "نظارة", "نظارات", Color.BLACK, "",
            "نظارة سوداء وُجدت على كرسي قرب المسبح.", "المسبح", "glasses.webp"), 14)

    def _background_reports(self, org, u, count):
        """Older, simpler reports spread over 90 days so lists and charts have history."""
        reporters = [u["demo_member"], u["demo_admin"]] + ([u["demo_member2"], u["demo_staff"]]
                                                            if Membership.objects.filter(user=u["demo_staff"], organization=org).exists() else [])
        reporters = [r for r in reporters if Membership.objects.filter(user=r, organization=org).exists()]
        locations = list(Location.objects.filter(organization=org).values_list("name", flat=True))
        samples = [
            ("بطاقة هوية جامعية", "وثائق وبطاقات", Color.WHITE, "بطاقة بلاستيكية بيضاء عليها شعار المؤسسة."),
            ("جاكيت رمادي", "ملابس", Color.GREY, "جاكيت قطني رمادي بقبعة."),
            ("شاحن لابتوب", "أجهزة إلكترونية", Color.BLACK, "شاحن أسود بكابل طويل."),
            ("قارورة ماء زرقاء", "أخرى", Color.BLUE, "قارورة ماء معدنية زرقاء."),
            ("سلسلة مفاتيح", "مفاتيح", Color.SILVER, "ثلاثة مفاتيح فضية في حلقة."),
            ("دفتر ملاحظات", "أخرى", Color.RED, "دفتر بغلاف أحمر."),
            ("سماعات سلكية بيضاء", "سماعات", Color.WHITE, "سماعات أذن سلكية بيضاء."),
            ("محفظة بطاقات سوداء", "محافظ", Color.BLACK, "حافظة بطاقات رفيعة سوداء."),
        ]
        for index in range(count):
            title, category, color, description = samples[index % len(samples)]
            kind = Report.ReportType.LOST if index % 2 == 0 else Report.ReportType.FOUND
            reporter = reporters[index % len(reporters)]
            hours = self.rng.randint(24 * 12, 24 * 90)
            report = self._report(org, reporter, kind, Item(
                title, category, color, "", description, self.rng.choice(locations)), hours, run_engine=False)
            # Older reports are mostly resolved or closed, like a real archive.
            if index % 3 == 0:
                Report.objects.filter(pk=report.pk).update(status=Report.Status.CLOSED)
