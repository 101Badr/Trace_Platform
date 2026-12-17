"""
Reports views (function-based). Every lookup starts from `scoped_reports(request)`
so a record from another organization — or another member — is a 404, even
when its id is typed into the URL.
"""

import mimetypes

import segno
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import has_org_perm, org_permission_required, organization_required
from accounts.roles import ADMIN_ROLES, FOUND_REPORT_ROLES, TEAM_ROLES
from matching.models import ActivityLog, Claim, Match
from matching.services import generate_matches_for_report, log_activity

from .forms import CategoryForm, LocationForm, ReportFilterForm, ReportForm
from .models import COLOR_SWATCHES, Category, Location, Report, ReportImage

PAGE_SIZE = 12


# ---------------------------------------------------------------------------
# Scoping helpers
# ---------------------------------------------------------------------------
def scoped_reports(request):
    """Reports the current user may see in the active organization."""
    queryset = Report.objects.filter(organization=request.organization)
    if request.membership.role not in TEAM_ROLES:
        queryset = queryset.filter(reporter=request.user)
    return queryset


def can_report_found(request) -> bool:
    """FOUND reports are registered by the organization's team (admins and staff) only."""
    return has_org_perm(request, "reports.add_found_report", FOUND_REPORT_ROLES)


def can_edit_report(request, report: Report) -> bool:
    if report.is_terminal or not has_org_perm(request, "reports.change_report"):
        return False
    return request.membership.role in TEAM_ROLES or report.reporter_id == request.user.pk


def is_locked_by_recovery(report: Report) -> bool:
    """A report attached to an approved claim or a handover cannot be deleted."""
    if report.is_lost:
        return Claim.objects.filter(match__lost_report=report,
                                    status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists()
    return report.has_handover() or Claim.objects.filter(
        found_report=report, status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists()


def can_delete_report(request, report: Report) -> bool:
    if not has_org_perm(request, "reports.delete_report"):
        return False
    if request.membership.role not in ADMIN_ROLES and report.reporter_id != request.user.pk:
        return False
    return not is_locked_by_recovery(report)


def can_view_private(request, report: Report) -> bool:
    return report.reporter_id == request.user.pk or has_org_perm(
        request, "reports.view_private_details", TEAM_ROLES
    )


def apply_filters(queryset, form):
    data = form.cleaned_data
    if data.get("q"):
        q = data["q"].strip()
        queryset = queryset.filter(
            Q(title__icontains=q) | Q(description__icontains=q) | Q(brand__icontains=q)
            | Q(reference_number__iexact=q) | Q(reference_number__icontains=q.upper())
        )
    if data.get("type"):
        queryset = queryset.filter(report_type=data["type"])
    if data.get("category"):
        queryset = queryset.filter(category=data["category"])
    if data.get("color"):
        queryset = queryset.filter(color=data["color"])
    if data.get("location"):
        queryset = queryset.filter(location=data["location"])
    if data.get("status"):
        queryset = queryset.filter(status=data["status"])
    if data.get("date_from"):
        queryset = queryset.filter(event_datetime__date__gte=data["date_from"])
    if data.get("date_to"):
        queryset = queryset.filter(event_datetime__date__lte=data["date_to"])
    return queryset.order_by(data.get("sort") or "-created_at", "-pk")


def _save_images(report, files):
    for uploaded in files:
        ReportImage.objects.create(report=report, image=uploaded)


# ---------------------------------------------------------------------------
# List / search
# ---------------------------------------------------------------------------
@org_permission_required("reports.view_report")
def report_list(request):
    form = ReportFilterForm(request.GET or None, organization=request.organization)
    queryset = scoped_reports(request).select_related("category", "location", "reporter").prefetch_related("images")
    if form.is_bound and form.is_valid():
        queryset = apply_filters(queryset, form)
    elif form.is_bound:
        messages.warning(request, "بعض عوامل التصفية غير صحيحة وتم تجاهلها.")
    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    view_mode = request.GET.get("view", "grid")
    context = {
        "form": form,
        "page": page,
        "view_mode": view_mode if view_mode in {"grid", "table"} else "grid",
        "active_filters": form.is_bound and form.is_valid() and any(
            v for k, v in form.cleaned_data.items() if k != "sort"),
        "total": page.paginator.count,
    }
    return render(request, "reports/report_list.html", context)


# ---------------------------------------------------------------------------
# Create (wizard) / success
# ---------------------------------------------------------------------------
@org_permission_required("reports.add_report")
def report_create(request):
    can_inventory = has_org_perm(request, "reports.view_inventory", TEAM_ROLES)
    can_found = can_report_found(request)
    initial_type = request.GET.get("type", "").upper()
    if not can_found:
        # Hidden buttons are not protection: a direct link or a forged POST asking for FOUND is refused.
        requested = request.POST.get("report_type", "") if request.method == "POST" else initial_type
        if requested.upper() == Report.ReportType.FOUND:
            raise PermissionDenied("تسجيل بلاغات العثور مقصور على موظفي المؤسسة ومديريها.")
    if request.method == "POST":
        form = ReportForm(request.POST, request.FILES, organization=request.organization,
                          can_manage_inventory=can_inventory, can_report_found=can_found)
        if form.is_valid():
            with transaction.atomic():
                report = form.save(commit=False)
                report.organization = request.organization
                report.reporter = request.user
                if report.report_type == Report.ReportType.FOUND and can_inventory and not report.received_at:
                    report.received_at = timezone.now()
                report.save()
                _save_images(report, form.cleaned_data["images"])
                log_activity(request.organization, ActivityLog.Action.REPORT_CREATED,
                             f"بلاغ {report.get_report_type_display()} جديد: {report.title}",
                             user=request.user, report=report)
            summary = generate_matches_for_report(report.pk, actor=request.user)
            request.session["last_match_run"] = {"report": report.pk, "created": summary.created}
            messages.success(request, f"تم تسجيل البلاغ بنجاح. الرقم المرجعي: {report.reference_number}")
            return redirect("reports:success", pk=report.pk)
        messages.error(request, "تعذر حفظ البلاغ. راجع الحقول المظللة بالأحمر.")
    else:
        initial = {"event_datetime": timezone.localtime().replace(second=0, microsecond=0)}
        if initial_type in Report.ReportType.values:
            initial["report_type"] = initial_type
        if not can_found:
            initial["report_type"] = Report.ReportType.LOST
        form = ReportForm(initial=initial, organization=request.organization, can_manage_inventory=can_inventory,
                          can_report_found=can_found)
    return render(request, "reports/report_form.html", _form_context(request, form, None))


def _form_context(request, form, report):
    categories = Category.objects.filter(organization=request.organization, is_active=True)
    locations = Location.objects.filter(organization=request.organization, is_active=True)
    # Members only report LOST items: the type step is skipped for them (the server enforces it too).
    show_type_step = report is not None or can_report_found(request)
    return {
        "form": form,
        "report": report,
        "show_type_step": show_type_step,
        "step_shift": 0 if show_type_step else -1,
        "categories": categories,
        "locations": locations,
        "map_locations": [loc for loc in locations if loc.map_x is not None and loc.map_y is not None],
        "color_swatches": COLOR_SWATCHES,
        "max_images": settings.MAX_IMAGES_PER_REPORT,
    }


@org_permission_required("reports.view_report")
def report_success(request, pk):
    report = get_object_or_404(scoped_reports(request).select_related("category", "location"), pk=pk)
    run = request.session.pop("last_match_run", None)
    new_matches = run["created"] if run and run.get("report") == report.pk else None
    return render(request, "reports/report_success.html", {"report": report, "new_matches": new_matches})


# ---------------------------------------------------------------------------
# Detail
# ---------------------------------------------------------------------------
@org_permission_required("reports.view_report")
def report_detail(request, pk):
    report = get_object_or_404(
        scoped_reports(request).select_related("category", "location", "reporter", "organization"), pk=pk
    )
    side = "lost_report" if report.is_lost else "found_report"
    matches = (
        Match.objects.filter(organization=request.organization, **{side: report})
        .select_related("lost_report__category", "found_report__category", "lost_report__location",
                        "found_report__location")
        .prefetch_related("lost_report__images", "found_report__images")
        .exclude(status=Match.Status.REJECTED)
        .order_by("-score")
    )
    timeline = ActivityLog.objects.filter(organization=request.organization, report=report).select_related("user")[:20]
    handover = None
    if report.report_type == Report.ReportType.FOUND:
        handover = getattr(report, "handover", None)
    context = {
        "report": report,
        "images": report.images.all(),
        "matches": matches if has_org_perm(request, "matching.view_match") else [],
        "timeline": timeline,
        "handover": handover,
        "can_edit": can_edit_report(request, report),
        "can_delete": can_delete_report(request, report),
        "can_view_private": can_view_private(request, report),
        "is_team": request.membership.role in TEAM_ROLES,
        "color_swatches": COLOR_SWATCHES,
    }
    return render(request, "reports/report_detail.html", context)


# ---------------------------------------------------------------------------
# Update / delete
# ---------------------------------------------------------------------------
@org_permission_required("reports.change_report")
def report_update(request, pk):
    report = get_object_or_404(scoped_reports(request), pk=pk)
    if not can_edit_report(request, report):
        raise PermissionDenied("لا يمكنك تعديل هذا البلاغ.")
    can_inventory = has_org_perm(request, "reports.view_inventory", TEAM_ROLES)
    existing = report.images.count()
    before = report.matching_snapshot()
    if request.method == "POST":
        form = ReportForm(request.POST, request.FILES, instance=report, organization=request.organization,
                          can_manage_inventory=can_inventory, can_report_found=can_report_found(request),
                          existing_image_count=existing)
        if form.is_valid():
            with transaction.atomic():
                report = form.save()
                _save_images(report, form.cleaned_data["images"])
                log_activity(request.organization, ActivityLog.Action.REPORT_UPDATED, f"تعديل البلاغ {report.title}",
                             user=request.user, report=report)
            if report.matching_snapshot() != before:
                summary = generate_matches_for_report(report.pk, actor=request.user)
                messages.info(request, f"أعيد تشغيل محرك المطابقة: {summary.created} جديدة، {summary.updated} محدثة.")
            messages.success(request, "تم حفظ التعديلات.")
            return redirect(report)
        messages.error(request, "تعذر حفظ التعديلات. راجع الحقول المظللة.")
    else:
        form = ReportForm(instance=report, organization=request.organization, can_manage_inventory=can_inventory,
                          can_report_found=can_report_found(request), existing_image_count=existing)
    context = _form_context(request, form, report)
    context["existing_images"] = report.images.all()
    return render(request, "reports/report_form.html", context)


@org_permission_required("reports.view_report")
def report_delete(request, pk):
    """GET → confirmation page, POST → delete. Never deletes on GET."""
    report = get_object_or_404(scoped_reports(request), pk=pk)
    if not can_delete_report(request, report):
        if is_locked_by_recovery(report):
            messages.error(request, "لا يمكن حذف بلاغ مرتبط بعملية استرجاع معتمدة أو تسليم موثق.")
            return redirect(report)
        raise PermissionDenied("ليست لديك صلاحية حذف هذا البلاغ.")
    if request.method == "POST":
        reference = report.reference_number
        try:
            with transaction.atomic():
                log_activity(request.organization, ActivityLog.Action.REPORT_DELETED,
                             f"حذف البلاغ {reference} ({report.title})", user=request.user)
                for image in report.images.all():
                    image.image.delete(save=False)
                report.delete()
        except ProtectedError:
            messages.error(request, "لا يمكن حذف هذا البلاغ لأنه مرتبط بعملية تسليم موثقة.")
            return redirect("reports:detail", pk=pk)
        messages.success(request, f"تم حذف البلاغ {reference}.")
        return redirect("reports:list")
    return render(request, "reports/report_confirm_delete.html", {
        "report": report,
        "match_count": Match.objects.filter(Q(lost_report=report) | Q(found_report=report)).count(),
    })


@require_POST
@org_permission_required("reports.delete_reportimage")
def report_image_delete(request, pk):
    image = get_object_or_404(ReportImage.objects.select_related("report"), pk=pk,
                              report__in=scoped_reports(request))
    if not can_edit_report(request, image.report):
        raise PermissionDenied
    report = image.report
    image.image.delete(save=False)
    image.delete()
    messages.success(request, "تم حذف الصورة.")
    return redirect("reports:update", pk=report.pk)


# ---------------------------------------------------------------------------
# Protected media
# ---------------------------------------------------------------------------
@organization_required
def report_image(request, pk):
    """Stream a private report image only to users allowed to see it.

    Team members of the image's organization may see it; a member may see
    images of their own reports, and of the FOUND item matched to their own
    LOST report only after a claim on it was approved.
    """
    image = get_object_or_404(ReportImage.objects.select_related("report"), pk=pk,
                              report__organization=request.organization)
    report = image.report
    allowed = request.membership.role in TEAM_ROLES or report.reporter_id == request.user.pk
    if not allowed and report.report_type == Report.ReportType.FOUND:
        allowed = Claim.objects.filter(found_report=report, claimant=request.user,
                                       status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists()
    if not allowed:
        raise Http404
    try:
        handle = image.image.open("rb")
    except (FileNotFoundError, ValueError) as exc:
        raise Http404("الصورة غير موجودة.") from exc
    content_type = mimetypes.guess_type(image.image.name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ---------------------------------------------------------------------------
# Inventory & QR
# ---------------------------------------------------------------------------
@org_permission_required("reports.view_inventory", TEAM_ROLES)
def inventory(request):
    queryset = (
        Report.objects.filter(organization=request.organization, report_type=Report.ReportType.FOUND)
        .select_related("category", "location")
        .prefetch_related("images")
        .annotate(
            match_count=Count("found_matches", filter=~Q(found_matches__status__in=["REJECTED", "CLOSED"]), distinct=True),
            open_claims=Count("claims_on_item", filter=Q(claims_on_item__status__in=["PENDING", "NEEDS_INFO"]), distinct=True),
            approved_claims=Count("claims_on_item", filter=Q(claims_on_item__status="APPROVED"), distinct=True),
        )
    )
    state = request.GET.get("state", "stored")
    if state == "stored":
        queryset = queryset.exclude(status__in=Report.TERMINAL_STATUSES)
    elif state == "returned":
        queryset = queryset.filter(status=Report.Status.RETURNED)
    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(reference_number__icontains=q.upper())
                                   | Q(storage_location__icontains=q))
    queryset = queryset.order_by("received_at", "created_at") if state == "stored" else queryset.order_by("-updated_at")
    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    stats = Report.objects.filter(organization=request.organization, report_type=Report.ReportType.FOUND).aggregate(
        stored=Count("pk", filter=~Q(status__in=list(Report.TERMINAL_STATUSES))),
        returned=Count("pk", filter=Q(status=Report.Status.RETURNED)),
        with_claims=Count("pk", filter=Q(claims_on_item__status__in=["PENDING", "NEEDS_INFO", "APPROVED"]), distinct=True),
    )
    return render(request, "reports/inventory.html", {"page": page, "state": state, "q": q, "stats": stats})


@org_permission_required("reports.view_inventory", TEAM_ROLES)
def report_qr(request, pk):
    """SVG QR label for a stored item. It only encodes the protected detail URL — no private data."""
    report = get_object_or_404(Report.objects.filter(organization=request.organization), pk=pk)
    url = request.build_absolute_uri(reverse("reports:detail", args=[report.pk]))
    qr = segno.make(url, error="m")
    svg = qr.svg_inline(scale=6, dark="#073D3B", light="#FFFFFF", border=2)
    if request.GET.get("download"):
        response = HttpResponse(svg, content_type="image/svg+xml")
        response["Content-Disposition"] = f'attachment; filename="{report.reference_number}-qr.svg"'
        return response
    return render(request, "reports/report_qr.html", {"report": report, "qr_svg": svg})


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
@org_permission_required("reports.view_category", TEAM_ROLES)
def category_list(request):
    categories = (Category.objects.filter(organization=request.organization)
                  .annotate(report_count=Count("reports")).order_by("-is_active", "name"))
    return render(request, "reports/category_list.html", {
        "categories": categories,
        "can_manage": has_org_perm(request, "reports.add_category", ADMIN_ROLES),
    })


@org_permission_required("reports.add_category", ADMIN_ROLES)
def category_create(request):
    return _category_form(request, Category(organization=request.organization), created=True)


@org_permission_required("reports.change_category", ADMIN_ROLES)
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk, organization=request.organization)
    return _category_form(request, category, created=False)


def _category_form(request, category, created):
    form = CategoryForm(request.POST or None, instance=category, organization=request.organization)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.organization = request.organization
        item.save()
        messages.success(request, "تمت إضافة الفئة." if created else "تم تحديث الفئة.")
        return redirect("reports:categories")
    return render(request, "reports/simple_form.html", {
        "form": form, "title": "فئة جديدة" if created else f"تعديل الفئة: {category.name}",
        "back_url": reverse("reports:categories"), "icon": "tags",
    })


@org_permission_required("reports.delete_category", ADMIN_ROLES)
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk, organization=request.organization)
    if request.method == "POST":
        if category.reports.exists():
            category.is_active = False
            category.save(update_fields=["is_active"])
            messages.warning(request, "الفئة مستخدمة في بلاغات، لذلك تم تعطيلها بدلاً من حذفها.")
        else:
            category.delete()
            messages.success(request, "تم حذف الفئة.")
        return redirect("reports:categories")
    return render(request, "main/components/confirm_delete.html", {
        "object_label": category.name, "title": "حذف فئة", "back_url": reverse("reports:categories"),
        "warning": "إذا كانت الفئة مستخدمة في بلاغات فسيتم تعطيلها فقط.",
    })


# ---------------------------------------------------------------------------
# Locations (with schematic SVG map)
# ---------------------------------------------------------------------------
@org_permission_required("reports.view_location", TEAM_ROLES)
def location_list(request):
    locations = (Location.objects.filter(organization=request.organization)
                 .annotate(report_count=Count("reports")).order_by("-is_active", "building", "name"))
    return render(request, "reports/location_list.html", {
        "locations": locations,
        "map_locations": [loc for loc in locations if loc.map_x is not None and loc.map_y is not None],
        "can_manage": has_org_perm(request, "reports.add_location", ADMIN_ROLES),
    })


@org_permission_required("reports.add_location", ADMIN_ROLES)
def location_create(request):
    return _location_form(request, Location(organization=request.organization), created=True)


@org_permission_required("reports.change_location", ADMIN_ROLES)
def location_update(request, pk):
    location = get_object_or_404(Location, pk=pk, organization=request.organization)
    return _location_form(request, location, created=False)


def _location_form(request, location, created):
    form = LocationForm(request.POST or None, instance=location, organization=request.organization)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.organization = request.organization
        item.save()
        messages.success(request, "تمت إضافة الموقع." if created else "تم تحديث الموقع.")
        return redirect("reports:locations")
    return render(request, "reports/simple_form.html", {
        "form": form, "title": "موقع جديد" if created else f"تعديل الموقع: {location.name}",
        "back_url": reverse("reports:locations"), "icon": "map-pin",
    })


@org_permission_required("reports.delete_location", ADMIN_ROLES)
def location_delete(request, pk):
    location = get_object_or_404(Location, pk=pk, organization=request.organization)
    if request.method == "POST":
        if location.reports.exists():
            location.is_active = False
            location.save(update_fields=["is_active"])
            messages.warning(request, "الموقع مستخدم في بلاغات، لذلك تم تعطيله بدلاً من حذفه.")
        else:
            location.delete()
            messages.success(request, "تم حذف الموقع.")
        return redirect("reports:locations")
    return render(request, "main/components/confirm_delete.html", {
        "object_label": str(location), "title": "حذف موقع", "back_url": reverse("reports:locations"),
        "warning": "إذا كان الموقع مستخدماً في بلاغات فسيتم تعطيله فقط.",
    })
