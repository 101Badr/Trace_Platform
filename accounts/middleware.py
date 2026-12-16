"""Resolve the active organization for every request — server side only."""

from .models import Membership, UserProfile


def resolve_active_membership(user):
    """Return the user's active Membership (or None).

    The stored `profile.active_organization` is only trusted if the user still
    has an active membership in an active organization; otherwise we fall back
    to the first valid membership and repair the profile.
    """
    if not user.is_authenticated:
        return None

    profile, _ = UserProfile.objects.get_or_create(user=user)
    memberships = Membership.objects.select_related("organization").filter(
        user=user, is_active=True, organization__is_active=True
    )

    membership = None
    if profile.active_organization_id:
        membership = memberships.filter(organization_id=profile.active_organization_id).first()
    if membership is None:
        membership = memberships.order_by("created_at").first()
        new_org_id = membership.organization_id if membership else None
        if profile.active_organization_id != new_org_id:
            profile.active_organization_id = new_org_id
            profile.save(update_fields=["active_organization", "updated_at"])
    return membership


class ActiveOrganizationMiddleware:
    """Attach `request.membership` and `request.organization` (None for visitors).

    Views never read an organization id from the client: every queryset is
    scoped with `request.organization`, which is derived from the database.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        membership = resolve_active_membership(request.user)
        request.membership = membership
        request.organization = membership.organization if membership else None
        return self.get_response(request)
