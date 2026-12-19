"""Small factories shared by the test suites of the three apps (not used at runtime)."""
from datetime import timedelta
from itertools import count

from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import Membership, Organization, UserProfile
from reports.models import Category, CategoryKind, Location, Report

User = get_user_model()
_seq = count(1)
PASSWORD = "Test-pass-2026!"


def make_org(name=None, org_type=Organization.OrganizationType.UNIVERSITY, **extra):
    n = next(_seq)
    org = Organization.objects.create(name=name or f"Org {n}", organization_type=org_type, **extra)
    Category.objects.create(organization=org, name="حقائب", kind=CategoryKind.BAGS, icon="backpack")
    Category.objects.create(organization=org, name="هواتف", kind=CategoryKind.PHONES, icon="smartphone")
    Category.objects.create(organization=org, name="محافظ", kind=CategoryKind.WALLETS, icon="wallet")
    Location.objects.create(organization=org, name="المكتبة", building="A", floor="1",
                            latitude=24.7240, longitude=46.6270, map_x=20, map_y=30)
    Location.objects.create(organization=org, name="المطعم", building="B", floor="0",
                            latitude=24.7229, longitude=46.6278, map_x=70, map_y=60)
    Location.objects.create(organization=org, name="فرع بعيد", building="Z", latitude=24.80, longitude=46.80)
    return org


def make_user(username=None, org=None, role=Membership.Role.MEMBER, **extra):
    username = username or f"user{next(_seq)}"
    user = User.objects.create_user(username=username, password=PASSWORD, email=f"{username}@example.com", **extra)
    if org is not None:
        add_member(user, org, role)
    return user


def add_member(user, org, role=Membership.Role.MEMBER, activate=True):
    membership = Membership.objects.create(user=user, organization=org, role=role)
    if activate:
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.active_organization = org
        profile.save()
    # Permission caches are per instance; drop them after group changes.
    for attr in ("_perm_cache", "_user_perm_cache", "_group_perm_cache"):
        user.__dict__.pop(attr, None)
    return membership


def make_report(org, reporter, report_type=Report.ReportType.LOST, *, category="حقائب", location="المكتبة",
                hours_ago=24, **fields):
    defaults = {
        "title": "حقيبة ظهر سوداء",
        "description": "حقيبة ظهر سوداء فيها لابتوب وشاحن",
        "color": "BLACK",
        "brand": "Samsonite",
    }
    defaults.update(fields)
    return Report.objects.create(
        organization=org, reporter=reporter, report_type=report_type,
        category=Category.objects.get(organization=org, name=category),
        location=Location.objects.get(organization=org, name=location) if location else None,
        event_datetime=timezone.now() - timedelta(hours=hours_ago), **defaults,
    )
