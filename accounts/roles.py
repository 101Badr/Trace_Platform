"""
Single source of truth for roles → Django Groups → Django Permissions.

Every organization role maps to one Django Group. The `sync_role_groups`
function (called by `setup_roles` and `seed_demo`, and after migrations)
creates the groups and attaches the permission codenames listed here.

The platform superuser can still add or remove *individual* permissions for a
user (or edit a group) in Django Admin; views always call `user.has_perm()` so
the change is reflected in the interface immediately.
"""

from django.contrib.auth.models import Group, Permission

from .models import Membership

Role = Membership.Role

ROLE_GROUP_NAMES: dict[str, str] = {
    Role.ADMIN: "Organization Admin",
    Role.STAFF: "Staff",
    Role.REVIEWER: "Reviewer",
    Role.MEMBER: "Member",
}

# Roles that work on the whole organization (not only their own records)
TEAM_ROLES = frozenset({Role.ADMIN, Role.STAFF, Role.REVIEWER})
REVIEW_ROLES = frozenset({Role.ADMIN, Role.REVIEWER})
HANDOVER_ROLES = frozenset({Role.ADMIN, Role.STAFF, Role.REVIEWER})
ADMIN_ROLES = frozenset({Role.ADMIN})
# Only the organization's team registers FOUND items; members report what they LOST.
FOUND_REPORT_ROLES = frozenset({Role.ADMIN, Role.STAFF})
# Who may see the staff & members directory (staff are deliberately excluded).
MEMBER_DIRECTORY_ROLES = frozenset({Role.ADMIN, Role.REVIEWER})

_REPORTS_BASE = [
    "reports.view_report",
    "reports.add_report",
    "reports.change_report",
    "reports.add_reportimage",
    "reports.delete_reportimage",
]

ROLE_PERMISSIONS: dict[str, list[str]] = {
    Role.ADMIN: [
        *_REPORTS_BASE,
        "reports.add_found_report",
        "reports.delete_report",
        "reports.view_private_details",
        "reports.view_inventory",
        "reports.view_category", "reports.add_category", "reports.change_category", "reports.delete_category",
        "reports.view_location", "reports.add_location", "reports.change_location", "reports.delete_location",
        "matching.view_match", "matching.change_match",
        "matching.view_claim", "matching.add_claim", "matching.change_claim",
        "matching.view_verification", "matching.add_verification",
        "matching.view_handover", "matching.add_handover",
        "matching.view_activitylog",
        "matching.view_analytics", "matching.export_reports",
        "accounts.view_organization", "accounts.change_organization",
        "accounts.view_membership", "accounts.add_membership",
        "accounts.change_membership", "accounts.delete_membership",
        "accounts.view_invitation", "accounts.add_invitation", "accounts.delete_invitation",
    ],
    Role.STAFF: [
        *_REPORTS_BASE,
        "reports.add_found_report",
        "reports.view_inventory",
        "reports.view_category", "reports.view_location",
        "matching.view_match",
        "matching.view_claim", "matching.add_claim",
        "matching.view_handover", "matching.add_handover",
        "matching.view_activitylog",
        "matching.view_analytics",
        "accounts.view_organization",
    ],
    Role.REVIEWER: [
        "reports.view_report",
        "reports.view_private_details",
        "reports.view_inventory",
        "reports.view_category", "reports.view_location",
        "matching.view_match", "matching.change_match",
        "matching.view_claim", "matching.change_claim",
        "matching.view_verification", "matching.add_verification",
        "matching.view_handover", "matching.add_handover",
        "matching.view_activitylog",
        "matching.view_analytics",
        "accounts.view_organization", "accounts.view_membership",
    ],
    Role.MEMBER: [
        *_REPORTS_BASE,
        "reports.delete_report",  # scoped to the member's own, unreturned reports in views
        "matching.view_match",    # scoped to matches of the member's own reports
        "matching.view_claim", "matching.add_claim",
        "accounts.view_organization",
    ],
}


def _resolve_permissions(codenames: list[str]) -> list[Permission]:
    resolved = []
    for dotted in codenames:
        app_label, codename = dotted.split(".", 1)
        try:
            resolved.append(Permission.objects.get(content_type__app_label=app_label, codename=codename))
        except Permission.DoesNotExist as exc:  # pragma: no cover - misconfiguration guard
            raise LookupError(f"Permission '{dotted}' does not exist. Did you run migrate?") from exc
    return resolved


def sync_role_groups() -> dict[str, int]:
    """Create/refresh the four role groups. Returns {group name: permission count}."""
    summary = {}
    for role, group_name in ROLE_GROUP_NAMES.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        group.permissions.set(_resolve_permissions(ROLE_PERMISSIONS[role]))
        summary[group_name] = group.permissions.count()
    return summary


def sync_user_groups(user) -> None:
    """Put the user in exactly the role groups of their active memberships.

    Groups that are not role groups (created manually by the superuser) are
    left untouched.
    """
    role_group_names = set(ROLE_GROUP_NAMES.values())
    wanted = {
        ROLE_GROUP_NAMES[role]
        for role in user.memberships.filter(is_active=True, organization__is_active=True)
        .values_list("role", flat=True)
    }
    current = set(user.groups.filter(name__in=role_group_names).values_list("name", flat=True))
    to_add = wanted - current
    to_remove = current - wanted
    if to_add:
        user.groups.add(*Group.objects.filter(name__in=to_add))
    if to_remove:
        user.groups.remove(*Group.objects.filter(name__in=to_remove))
    # Django caches permissions on the user object for the request.
    for cache_attr in ("_perm_cache", "_user_perm_cache", "_group_perm_cache"):
        if hasattr(user, cache_attr):
            delattr(user, cache_attr)
