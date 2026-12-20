"""
Accounts views: authentication, profile, onboarding, organizations,
members & invitations and dashboards. Function-based views only.
(Public pages and error pages live in the `main` app.)
"""

import mimetypes

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from matching.analytics import matches_needing_review, organization_metrics, reports_trend, top_categories
from matching.models import ActivityLog, Claim, Match
from matching.services import log_activity
from reports.models import Category, Location, Report

from .forms import (
    DEFAULT_CATEGORIES,
    DEFAULT_LOCATIONS,
    InvitationForm,
    JoinOrganizationForm,
    LoginForm,
    MembershipRoleForm,
    OnboardingOrganizationForm,
    OrganizationForm,
    ProfileForm,
    RegisterForm,
)
from .models import Invitation, Membership, Organization, UserProfile
from .permissions import has_org_perm, org_permission_required, organization_required
from .roles import ADMIN_ROLES, MEMBER_DIRECTORY_ROLES, TEAM_ROLES

User = get_user_model()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def _safe_next(request, fallback="accounts:dashboard"):
    candidate = request.POST.get("next") or request.GET.get("next")
    if candidate and url_has_allowed_host_and_scheme(candidate, allowed_hosts={request.get_host()},
                                                      require_https=request.is_secure()):
        return candidate
    return reverse(fallback)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, f"أهلاً بعودتك، {form.get_user().get_full_name() or form.get_user().username}.")
            return redirect(_safe_next(request))
        messages.error(request, "تعذر تسجيل الدخول. تحقق من البيانات.")
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "تم تسجيل الخروج. نراك قريباً.")
    return redirect("main:landing")


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "تم إنشاء حسابك بنجاح. الخطوة التالية: أنشئ مؤسستك أو انضم إلى مؤسسة.")
            next_url = request.POST.get("next", "")
            if next_url.startswith("/invite/"):
                return redirect(next_url)
            return redirect("accounts:onboarding")
        messages.error(request, "تعذر إنشاء الحساب. راجع الحقول المظللة.")
    return render(request, "accounts/register.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for field in form.fields.values():
        field.widget.attrs["class"] = "input"
    form.fields["old_password"].label = "كلمة المرور الحالية"
    form.fields["new_password1"].label = "كلمة المرور الجديدة"
    form.fields["new_password2"].label = "تأكيد كلمة المرور الجديدة"
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "تم تغيير كلمة المرور.")
        return redirect("accounts:profile")
    return render(request, "accounts/password_change.html", {"form": form})


@login_required
def profile(request):
    profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile_obj, user=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "تم تحديث ملفك الشخصي.")
            return redirect("accounts:profile")
        messages.error(request, "تعذر حفظ الملف الشخصي.")
    memberships = request.user.memberships.select_related("organization").order_by("-is_active", "organization__name")
    my_stats = Report.objects.filter(reporter=request.user).aggregate(
        total=Count("pk"), returned=Count("pk", filter=Q(status=Report.Status.RETURNED)))
    return render(request, "accounts/profile.html", {"form": form, "memberships": memberships, "my_stats": my_stats})


@login_required
def avatar(request, user_id):
    """Avatars are private: visible to the user and to colleagues in a shared organization."""
    target = get_object_or_404(UserProfile.objects.select_related("user"), user_id=user_id)
    if target.user_id != request.user.pk:
        shared = Membership.objects.filter(user=request.user, is_active=True,
                                           organization__memberships__user_id=user_id).exists()
        if not shared:
            raise Http404
    if not target.avatar:
        raise Http404
    content_type = mimetypes.guess_type(target.avatar.name)[0] or "application/octet-stream"
    return FileResponse(target.avatar.open("rb"), content_type=content_type)


# ---------------------------------------------------------------------------
# Onboarding & organizations
# ---------------------------------------------------------------------------
@login_required
def onboarding(request):
    memberships = request.user.memberships.filter(is_active=True, organization__is_active=True)
    return render(request, "accounts/onboarding.html", {"has_membership": memberships.exists()})


@login_required
def organization_create(request):
    initial_type = request.POST.get("organization_type") or Organization.OrganizationType.UNIVERSITY
    form = OnboardingOrganizationForm(
        request.POST or None,
        initial={"organization_type": initial_type,
                 "locations_text": "\n".join(DEFAULT_LOCATIONS[Organization.OrganizationType.UNIVERSITY])},
    )
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                organization = form.save()
                Membership.objects.create(user=request.user, organization=organization, role=Membership.Role.ADMIN)
                chosen = set(form.cleaned_data["categories"])
                Category.objects.bulk_create([
                    Category(organization=organization, name=name, kind=kind, icon=icon)
                    for name, kind, icon in DEFAULT_CATEGORIES if name in chosen
                ])
                Location.objects.bulk_create([
                    Location(organization=organization, name=name, is_storage="مكتب" in name)
                    for name in form.cleaned_data["locations_text"]
                ])
                profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
                profile_obj.active_organization = organization
                profile_obj.save(update_fields=["active_organization", "updated_at"])
                log_activity(organization, ActivityLog.Action.SETTINGS_CHANGED, "إنشاء المؤسسة وإكمال الإعداد الأولي",
                             user=request.user)
            messages.success(request, f"اكتمل إعداد «{organization.name}». أنت الآن مدير المؤسسة.")
            return redirect("accounts:dashboard")
        messages.error(request, "تعذر إنشاء المؤسسة. راجع البيانات.")
    return render(request, "accounts/organization_create.html", {
        "form": form,
        "type_choices": Organization.OrganizationType.choices,
        "default_locations": {key: "\n".join(value) for key, value in DEFAULT_LOCATIONS.items()},
        "type_icons": {"AIRPORT": "plane", "UNIVERSITY": "graduation-cap", "HOTEL": "bed-double",
                       "HOSPITAL": "hospital", "SCHOOL": "school", "MALL": "shopping-bag",
                       "TRANSIT": "train-front", "EVENTS": "ticket", "OTHER": "building-2"},
    })


@login_required
def join_organization(request):
    form = JoinOrganizationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        organization = form.organization
        membership, created = Membership.objects.get_or_create(
            user=request.user, organization=organization, defaults={"role": Membership.Role.MEMBER})
        if not created and not membership.is_active:
            messages.error(request, "عضويتك في هذه المؤسسة موقوفة. تواصل مع مدير المؤسسة.")
            return redirect("accounts:onboarding")
        profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
        profile_obj.active_organization = organization
        profile_obj.save(update_fields=["active_organization", "updated_at"])
        if created:
            messages.success(request, f"انضممت إلى «{organization.name}» كعضو. يمكنك الآن تسجيل بلاغاتك.")
        else:
            messages.info(request, f"أنت عضو في «{organization.name}» مسبقاً.")
        return redirect("accounts:dashboard")
    return render(request, "accounts/join_organization.html", {"form": form})


def accept_invitation(request, token):
    invitation = get_object_or_404(Invitation.objects.select_related("organization"), token=token)
    if not invitation.is_usable or not invitation.organization.is_active:
        return render(request, "accounts/invitation.html", {"invitation": invitation, "expired": True}, status=410)
    if not request.user.is_authenticated:
        return render(request, "accounts/invitation.html", {"invitation": invitation})
    if invitation.email and invitation.email.lower() != (request.user.email or "").lower():
        messages.error(request, "هذه الدعوة مخصصة لبريد إلكتروني آخر.")
        return render(request, "accounts/invitation.html", {"invitation": invitation, "wrong_user": True}, status=403)
    if request.method == "POST":
        with transaction.atomic():
            membership, created = Membership.objects.get_or_create(
                user=request.user, organization=invitation.organization, defaults={"role": invitation.role})
            if not created:
                membership.role = invitation.role
                membership.is_active = True
                membership.save()
            invitation.accepted_by = request.user
            invitation.accepted_at = timezone.now()
            invitation.save(update_fields=["accepted_by", "accepted_at"])
            profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
            profile_obj.active_organization = invitation.organization
            profile_obj.save(update_fields=["active_organization", "updated_at"])
            log_activity(invitation.organization, ActivityLog.Action.MEMBER_CHANGED,
                         f"انضمام {request.user.username} بدور {membership.get_role_display()} عبر دعوة",
                         user=request.user)
        messages.success(request, f"مرحباً بك في «{invitation.organization.name}».")
        return redirect("accounts:dashboard")
    return render(request, "accounts/invitation.html", {"invitation": invitation, "can_accept": True})


@require_POST
@login_required
def switch_organization(request):
    """The requested organization is accepted only if the user is an active member of it."""
    try:
        organization_id = int(request.POST.get("organization", ""))
    except ValueError:
        raise PermissionDenied
    membership = Membership.objects.filter(user=request.user, organization_id=organization_id, is_active=True,
                                           organization__is_active=True).select_related("organization").first()
    if membership is None:
        raise PermissionDenied("لست عضواً في هذه المؤسسة.")
    profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
    profile_obj.active_organization = membership.organization
    profile_obj.save(update_fields=["active_organization", "updated_at"])
    messages.success(request, f"المؤسسة النشطة الآن: {membership.organization.name}")
    return redirect("accounts:dashboard")


@org_permission_required("accounts.change_organization", ADMIN_ROLES)
def organization_settings(request):
    organization = request.organization
    form = OrganizationForm(request.POST or None, request.FILES or None, instance=organization)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            log_activity(organization, ActivityLog.Action.SETTINGS_CHANGED, "تحديث إعدادات المؤسسة", user=request.user)
            messages.success(request, "تم حفظ إعدادات المؤسسة.")
            return redirect("accounts:organization_settings")
        messages.error(request, "تعذر حفظ الإعدادات.")
    return render(request, "accounts/organization_settings.html", {"form": form, "organization": organization})


@require_POST
@org_permission_required("accounts.change_organization", ADMIN_ROLES)
def regenerate_join_code(request):
    code = request.organization.regenerate_join_code()
    messages.success(request, f"تم توليد رمز انضمام جديد: {code}. الرمز القديم لم يعد صالحاً.")
    return redirect("accounts:organization_settings")


@organization_required
def organization_logo(request, pk):
    if pk != request.organization.pk:
        raise Http404
    if not request.organization.logo:
        raise Http404
    content_type = mimetypes.guess_type(request.organization.logo.name)[0] or "application/octet-stream"
    return FileResponse(request.organization.logo.open("rb"), content_type=content_type)


# ---------------------------------------------------------------------------
# Members & invitations
# ---------------------------------------------------------------------------
@org_permission_required("accounts.view_membership", MEMBER_DIRECTORY_ROLES)
def member_list(request):
    members = (Membership.objects.filter(organization=request.organization)
               .select_related("user", "user__profile").order_by("-is_active", "role", "user__username"))
    role = request.GET.get("role", "")
    if role in Membership.Role.values:
        members = members.filter(role=role)
    can_manage = has_org_perm(request, "accounts.change_membership", ADMIN_ROLES)
    invitations = Invitation.objects.filter(organization=request.organization, accepted_at__isnull=True,
                                            expires_at__gt=timezone.now()) if can_manage else []
    return render(request, "accounts/member_list.html", {
        "members": members,
        "role_filter": role,
        "roles": Membership.Role.choices,
        "role_counts": dict(Membership.objects.filter(organization=request.organization, is_active=True)
                            .values_list("role").annotate(c=Count("pk"))),
        "can_manage": can_manage,
        "invitations": invitations,
        "invite_form": InvitationForm() if can_manage else None,
        "last_link": request.session.pop("last_invitation_link", None),
    })


@org_permission_required("accounts.change_membership", ADMIN_ROLES)
def member_update(request, pk):
    membership = get_object_or_404(Membership.objects.select_related("user"), pk=pk, organization=request.organization)
    if membership.user_id == request.user.pk:
        messages.warning(request, "لا يمكنك تعديل دورك بنفسك. اطلب ذلك من مدير آخر أو من مدير المنصة.")
        return redirect("accounts:members")
    form = MembershipRoleForm(request.POST or None, instance=membership)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.organization, ActivityLog.Action.MEMBER_CHANGED,
                     f"تعديل عضوية {membership.user.username}: {membership.get_role_display()}"
                     f"{'' if membership.is_active else ' (موقوفة)'}", user=request.user)
        messages.success(request, "تم تحديث العضوية.")
        return redirect("accounts:members")
    return render(request, "accounts/member_form.html", {"form": form, "membership": membership})


@org_permission_required("accounts.delete_membership", ADMIN_ROLES)
def member_remove(request, pk):
    membership = get_object_or_404(Membership.objects.select_related("user"), pk=pk, organization=request.organization)
    if membership.user_id == request.user.pk:
        messages.warning(request, "لا يمكنك إزالة نفسك من المؤسسة.")
        return redirect("accounts:members")
    if request.method == "POST":
        username = membership.user.username
        membership.delete()
        log_activity(request.organization, ActivityLog.Action.MEMBER_CHANGED, f"إزالة {username} من المؤسسة",
                     user=request.user)
        messages.success(request, f"تمت إزالة {username} من المؤسسة.")
        return redirect("accounts:members")
    return render(request, "main/components/confirm_delete.html", {
        "title": "إزالة عضو", "object_label": membership.user.get_full_name() or membership.user.username,
        "back_url": reverse("accounts:members"),
        "warning": "سيفقد المستخدم الوصول إلى بيانات المؤسسة، وتبقى بلاغاته محفوظة.",
        "confirm_label": "إزالة العضو",
    })


@require_POST
@org_permission_required("accounts.add_invitation", ADMIN_ROLES)
def invitation_create(request):
    form = InvitationForm(request.POST)
    if form.is_valid():
        invitation = form.save(commit=False)
        invitation.organization = request.organization
        invitation.created_by = request.user
        invitation.save()
        link = request.build_absolute_uri(invitation.get_absolute_url())
        messages.success(request, f"تم إنشاء دعوة بدور {invitation.get_role_display()}. انسخ الرابط من قائمة الدعوات.")
        request.session["last_invitation_link"] = link
    else:
        messages.error(request, "تعذر إنشاء الدعوة: " + " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("accounts:members")


@require_POST
@org_permission_required("accounts.delete_invitation", ADMIN_ROLES)
def invitation_revoke(request, pk):
    invitation = get_object_or_404(Invitation, pk=pk, organization=request.organization, accepted_at__isnull=True)
    invitation.delete()
    messages.success(request, "تم إلغاء الدعوة.")
    return redirect("accounts:members")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@organization_required
def dashboard(request):
    organization = request.organization
    membership = request.membership
    if membership.role in TEAM_ROLES:
        metrics = organization_metrics(organization)
        context = {
            "metrics": metrics,
            "review_queue": matches_needing_review(organization) if has_org_perm(request, "matching.view_match") else [],
            "activity": ActivityLog.objects.filter(organization=organization).select_related("user", "report")[:8],
            "chart_data": {"trend": reports_trend(organization, 30)},
            "needs_charts": True,
            "categories": top_categories(organization, limit=5),
            "pending_claims": Claim.objects.filter(match__organization=organization,
                                                   status__in=Claim.OPEN_STATUSES)
                                           .select_related("match__found_report", "claimant")
                                           .order_by("submitted_at")[:5],
        }
        return render(request, "accounts/dashboard_team.html", context)

    my_reports = Report.objects.filter(organization=organization, reporter=request.user)
    my_matches = (Match.objects.filter(organization=organization, lost_report__reporter=request.user)
                  .exclude(status__in=[Match.Status.REJECTED, Match.Status.CLOSED])
                  .select_related("lost_report", "found_report__category", "found_report__location")
                  .order_by("-score")[:6])
    context = {
        "my_reports": my_reports.select_related("category", "location").prefetch_related("images")[:6],
        "my_matches": my_matches,
        "my_claims": Claim.objects.filter(claimant=request.user, match__organization=organization)
                                  .select_related("match__lost_report")[:5],
        "my_stats": my_reports.aggregate(
            total=Count("pk"),
            open=Count("pk", filter=~Q(status__in=list(Report.TERMINAL_STATUSES))),
            returned=Count("pk", filter=Q(status=Report.Status.RETURNED)),
        ),
    }
    return render(request, "accounts/dashboard_member.html", context)
