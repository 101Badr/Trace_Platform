"""Organization-aware values available in every template: active organization, membership,
role flags and the permission-driven navigation. (Site-wide values: main/context_processors.py.)"""

from .permissions import has_org_perm
from .roles import ADMIN_ROLES, FOUND_REPORT_ROLES, MEMBER_DIRECTORY_ROLES, REVIEW_ROLES, TEAM_ROLES


def platform(request):
    context = {
        "active_org": getattr(request, "organization", None),
        "active_membership": getattr(request, "membership", None),
    }
    membership = context["active_membership"]
    user = getattr(request, "user", None)
    if membership is not None and user is not None and user.is_authenticated:
        from matching.models import Notification

        context.update(
            {
                "user_memberships": user.memberships.select_related("organization").filter(
                    is_active=True, organization__is_active=True
                ),
                "unread_notifications": Notification.objects.filter(
                    recipient=user, organization=membership.organization, is_read=False
                ).count(),
                "is_team": membership.role in TEAM_ROLES,
                "is_org_admin": membership.role in ADMIN_ROLES,
                "is_reviewer": membership.role in REVIEW_ROLES,
                "nav": {
                    "inventory": has_org_perm(request, "reports.view_inventory", TEAM_ROLES),
                    "locations": has_org_perm(request, "reports.view_location", TEAM_ROLES),
                    "analytics": has_org_perm(request, "matching.view_analytics", TEAM_ROLES),
                    "members": has_org_perm(request, "accounts.view_membership", MEMBER_DIRECTORY_ROLES),
                    "settings": has_org_perm(request, "accounts.change_organization", ADMIN_ROLES),
                    "claims": has_org_perm(request, "matching.view_claim"),
                    "matches": has_org_perm(request, "matching.view_match"),
                    "add_report": has_org_perm(request, "reports.add_report"),
                    "add_found_report": has_org_perm(request, "reports.add_found_report", FOUND_REPORT_ROLES),
                },
            }
        )
    return context
