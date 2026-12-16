"""
Authorization helpers shared by the three apps.

Rule of thumb used everywhere in TRACE:

    allowed = user.has_perm(<app.codename>)          # Django permission (Groups / individual)
              AND membership.role in <allowed roles>  # role inside the ACTIVE organization
              AND <object belongs to request.organization>  (+ ownership for members)

Hiding a button in a template is never treated as protection: every view
re-checks with these helpers and raises PermissionDenied (→ 403 page).
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def get_membership(request):
    return getattr(request, "membership", None)


def has_org_perm(request, perm: str, roles=None) -> bool:
    """True if the user holds `perm` and (optionally) one of `roles` in the active organization."""
    membership = get_membership(request)
    if membership is None or not request.user.is_authenticated:
        return False
    if not request.user.has_perm(perm):
        return False
    if roles is not None and membership.role not in roles:
        return False
    return True


def organization_required(view_func):
    """Login + an active membership in an active organization.

    Users without an organization are sent to onboarding instead of an empty dashboard.
    """

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if get_membership(request) is None:
            messages.info(request, "أكمل إعداد حسابك أولاً: أنشئ مؤسسة أو انضم إلى مؤسسة قائمة.")
            return redirect("accounts:onboarding")
        return view_func(request, *args, **kwargs)

    return _wrapped


def org_permission_required(perm: str, roles=None):
    """Decorator: organization_required + has_org_perm, otherwise 403."""

    def decorator(view_func):
        @organization_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not has_org_perm(request, perm, roles):
                raise PermissionDenied("ليست لديك صلاحية لتنفيذ هذا الإجراء في هذه المؤسسة.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
