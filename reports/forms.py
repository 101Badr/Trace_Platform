from datetime import timedelta

from django import forms
from django.conf import settings
from django.utils import timezone

from accounts.forms import StyledFormMixin

from .models import Category, Color, Location, Report
from .validators import validate_image_file


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """A file field that accepts several images and validates each one on the server."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleImageInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_clean = super().clean
        if isinstance(data, (list, tuple)):
            files = [single_clean(item, initial) for item in data if item]
        else:
            files = [single_clean(data, initial)] if data else []
        for uploaded in files:
            validate_image_file(uploaded)
        return files


class ReportForm(StyledFormMixin, forms.ModelForm):
    """One server-validated form rendered as a 5-step wizard by main/static/main/js/forms.js."""

    images = MultipleImageField(label="صور العنصر")

    class Meta:
        model = Report
        fields = [
            "report_type", "category", "title", "brand", "color", "description",
            "location", "location_details", "event_datetime",
            "distinguishing_marks", "private_details", "storage_location", "received_at",
        ]
        widgets = {
            "report_type": forms.RadioSelect,
            "color": forms.RadioSelect,
            "event_datetime": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "received_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "صف العنصر: الشكل، الحجم، المحتويات الظاهرة…"}),
            "private_details": forms.Textarea(attrs={"rows": 3, "placeholder": "معلومة لا يعرفها إلا المالك — لن تظهر للعامة."}),
        }

    def __init__(self, *args, organization, can_manage_inventory=False, can_report_found=False,
                 existing_image_count=0, **kwargs):
        self.organization = organization
        self.can_report_found = can_report_found
        self.existing_image_count = existing_image_count
        super().__init__(*args, **kwargs)
        # Never trust ids from the client: only this organization's active records are valid choices.
        self.fields["category"].queryset = Category.objects.filter(organization=organization, is_active=True)
        self.fields["location"].queryset = Location.objects.filter(organization=organization, is_active=True)
        self.fields["category"].empty_label = "اختر الفئة"
        self.fields["location"].empty_label = "اختر الموقع"
        self.fields["color"].choices = [("", "غير محدد")] + list(Color.choices)
        self.fields["color"].required = False
        self.fields["report_type"].choices = list(Report.ReportType.choices)
        if not can_report_found and not self.instance.pk:
            # Members may only report what they lost: FOUND is not even a valid choice for them.
            self.fields["report_type"].choices = [(Report.ReportType.LOST, Report.ReportType.LOST.label)]
            self.fields["report_type"].initial = Report.ReportType.LOST
        self.fields["event_datetime"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]
        self.fields["received_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]
        now = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        self.fields["event_datetime"].widget.attrs["max"] = now
        self.fields["received_at"].widget.attrs["max"] = now
        if not can_manage_inventory:
            # Members cannot set storage data.
            del self.fields["storage_location"]
            del self.fields["received_at"]
        if self.instance.pk:
            # The type of an existing report cannot change (it would invalidate matches & claims).
            self.fields["report_type"].disabled = True
        self._style_fields()

    def clean_report_type(self):
        value = self.cleaned_data["report_type"]
        if self.instance.pk:
            return self.instance.report_type  # never changes after creation (field is disabled too)
        if value == Report.ReportType.FOUND and not self.can_report_found:
            raise forms.ValidationError("تسجيل بلاغات العثور مقصور على فريق المؤسسة.")
        return value

    def clean_event_datetime(self):
        value = self.cleaned_data["event_datetime"]
        if value and value > timezone.now() + timedelta(minutes=5):
            raise forms.ValidationError("لا يمكن أن يكون تاريخ الفقد أو العثور في المستقبل.")
        return value

    def clean_received_at(self):
        value = self.cleaned_data.get("received_at")
        if value and value > timezone.now() + timedelta(minutes=5):
            raise forms.ValidationError("لا يمكن أن يكون تاريخ الاستلام في المستقبل.")
        return value

    def clean_category(self):
        category = self.cleaned_data["category"]
        if category.organization_id != self.organization.pk:
            raise forms.ValidationError("الفئة المختارة لا تتبع مؤسستك.")
        return category

    def clean_location(self):
        location = self.cleaned_data.get("location")
        if location and location.organization_id != self.organization.pk:
            raise forms.ValidationError("الموقع المختار لا يتبع مؤسستك.")
        return location

    def clean_images(self):
        images = self.cleaned_data.get("images") or []
        if len(images) + self.existing_image_count > settings.MAX_IMAGES_PER_REPORT:
            raise forms.ValidationError(f"الحد الأقصى {settings.MAX_IMAGES_PER_REPORT} صور لكل بلاغ.")
        return images

    def clean(self):
        cleaned = super().clean()
        event = cleaned.get("event_datetime")
        received = cleaned.get("received_at")
        if event and received and received < event:
            self.add_error("received_at", "تاريخ الاستلام في المخزن لا يمكن أن يسبق تاريخ العثور.")
        if cleaned.get("report_type") == Report.ReportType.LOST and "storage_location" in self.fields:
            cleaned["storage_location"] = ""
            cleaned["received_at"] = None
        return cleaned

    def _post_clean(self):
        # Organization is set by the view (never from POST) before model validation runs.
        self.instance.organization = self.organization
        super()._post_clean()


class ReportFilterForm(forms.Form):
    """GET form — reading data never changes it."""

    SORT_CHOICES = [
        ("-created_at", "الأحدث"),
        ("created_at", "الأقدم"),
        ("-event_datetime", "تاريخ الحدث (الأحدث)"),
        ("event_datetime", "تاريخ الحدث (الأقدم)"),
        ("title", "الاسم (أ-ي)"),
    ]

    q = forms.CharField(label="بحث", required=False)
    type = forms.ChoiceField(label="النوع", required=False, choices=[("", "كل الأنواع")] + list(Report.ReportType.choices))
    category = forms.ModelChoiceField(label="الفئة", required=False, queryset=Category.objects.none(), empty_label="كل الفئات")
    color = forms.ChoiceField(label="اللون", required=False, choices=[("", "كل الألوان")] + list(Color.choices))
    location = forms.ModelChoiceField(label="الموقع", required=False, queryset=Location.objects.none(), empty_label="كل المواقع")
    status = forms.ChoiceField(label="الحالة", required=False, choices=[("", "كل الحالات")] + list(Report.Status.choices))
    date_from = forms.DateField(label="من تاريخ", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(label="إلى تاريخ", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    sort = forms.ChoiceField(label="الترتيب", required=False, choices=SORT_CHOICES)

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(organization=organization)
        self.fields["location"].queryset = Location.objects.filter(organization=organization)
        for field in self.fields.values():
            css = "input select" if isinstance(field.widget, forms.Select) else "input"
            field.widget.attrs["class"] = css

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("date_from") and cleaned.get("date_to") and cleaned["date_from"] > cleaned["date_to"]:
            self.add_error("date_to", "تاريخ النهاية يسبق تاريخ البداية.")
        return cleaned


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "kind", "icon", "is_active"]

    def __init__(self, *args, organization, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["icon"].widget.attrs["dir"] = "ltr"

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        duplicate = Category.objects.filter(organization=self.organization, name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("توجد فئة بنفس الاسم في مؤسستك.")
        return name

    def clean_icon(self):
        icon = self.cleaned_data["icon"].strip().lower()
        if not icon.replace("-", "").isalnum():
            raise forms.ValidationError("اسم الأيقونة يحتوي على حروف إنجليزية وأرقام وشرطات فقط.")
        return icon


class LocationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Location
        fields = ["name", "building", "floor", "latitude", "longitude", "map_x", "map_y", "is_storage", "is_active"]

    def __init__(self, *args, organization, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)
        self._style_fields()
        for name in ("latitude", "longitude", "map_x", "map_y"):
            self.fields[name].widget.attrs["dir"] = "ltr"
        self.fields["map_x"].widget.attrs.update({"min": 0, "max": 100})
        self.fields["map_y"].widget.attrs.update({"min": 0, "max": 100})

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        duplicate = Location.objects.filter(organization=self.organization, name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("يوجد موقع بنفس الاسم في مؤسستك.")
        return name

    def clean(self):
        cleaned = super().clean()
        lat, lon = cleaned.get("latitude"), cleaned.get("longitude")
        if (lat is None) != (lon is None):
            raise forms.ValidationError("أدخل خط العرض وخط الطول معاً أو اتركهما فارغين.")
        if lat is not None and not -90 <= lat <= 90:
            self.add_error("latitude", "خط العرض بين -90 و 90.")
        if lon is not None and not -180 <= lon <= 180:
            self.add_error("longitude", "خط الطول بين -180 و 180.")
        for name in ("map_x", "map_y"):
            value = cleaned.get(name)
            if value is not None and value > 100:
                self.add_error(name, "القيمة بين 0 و 100.")
        return cleaned
