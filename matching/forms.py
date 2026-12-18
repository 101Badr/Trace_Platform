from datetime import timedelta

from django import forms
from django.utils import timezone

from accounts.forms import StyledFormMixin
from reports.models import Category, Location
from reports.validators import validate_image_file

from .models import Claim, Match
from .services import VERIFICATION_CHECKLIST


class MatchFilterForm(forms.Form):
    SCORE_CHOICES = [("", "كل الدرجات"), ("85", "مرتفع (85+)"), ("65", "محتمل (65+)"), ("45", "منخفض (45+)")]
    SORT_CHOICES = [("-score", "الأعلى تشابهاً"), ("-created_at", "الأحدث اكتشافاً"), ("created_at", "الأقدم")]

    min_score = forms.ChoiceField(label="الدرجة", required=False, choices=SCORE_CHOICES)
    status = forms.ChoiceField(label="الحالة", required=False, choices=[("", "كل الحالات")] + list(Match.Status.choices))
    category = forms.ModelChoiceField(label="الفئة", required=False, queryset=Category.objects.none(), empty_label="كل الفئات")
    location = forms.ModelChoiceField(label="الموقع", required=False, queryset=Location.objects.none(), empty_label="كل المواقع")
    date_from = forms.DateField(label="من", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(label="إلى", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    sort = forms.ChoiceField(label="الترتيب", required=False, choices=SORT_CHOICES)

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(organization=organization)
        self.fields["location"].queryset = Location.objects.filter(organization=organization)
        for field in self.fields.values():
            field.widget.attrs["class"] = "input select" if isinstance(field.widget, forms.Select) else "input"


class MatchNoteForm(StyledFormMixin, forms.Form):
    note = forms.CharField(label="ملاحظة", required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, require_note=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["note"].required = require_note
        self._style_fields()


class ClaimForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Claim
        fields = ["ownership_description", "hidden_details", "proof_file"]
        widgets = {
            "ownership_description": forms.Textarea(attrs={
                "rows": 4, "placeholder": "صف علامة مميزة لا تظهر في الصور: خدش، ملصق، نقش، تعليقة…"}),
            "hidden_details": forms.Textarea(attrs={
                "rows": 3, "placeholder": "محتويات الحقيبة، آخر أرقام الرقم التسلسلي، خلفية شاشة الهاتف…"}),
            "proof_file": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_ownership_description(self):
        text = self.cleaned_data["ownership_description"].strip()
        if len(text) < 15:
            raise forms.ValidationError("اكتب وصفاً أوضح (15 حرفاً على الأقل) يساعد الموظف على التحقق.")
        return text

    def clean_proof_file(self):
        proof = self.cleaned_data.get("proof_file")
        if proof and hasattr(proof, "content_type"):
            validate_image_file(proof)
        return proof


class ClaimDecisionForm(StyledFormMixin, forms.Form):
    DECISIONS = [("approve", "اعتماد الملكية"), ("need_info", "طلب معلومات إضافية"), ("reject", "رفض المطالبة")]

    decision = forms.ChoiceField(label="القرار", choices=DECISIONS, widget=forms.RadioSelect)
    notes = forms.CharField(label="ملاحظات وسبب القرار", required=False, max_length=1000,
                            widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in VERIFICATION_CHECKLIST.items():
            self.fields[f"check_{key}"] = forms.BooleanField(label=label, required=False)
        self._style_fields()

    def checklist(self) -> dict[str, bool]:
        return {key: bool(self.cleaned_data.get(f"check_{key}")) for key in VERIFICATION_CHECKLIST}

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        if decision in {"reject", "need_info"} and not (cleaned.get("notes") or "").strip():
            self.add_error("notes", "اكتب السبب أو المعلومات المطلوبة.")
        if decision == "approve" and not all(cleaned.get(f"check_{key}") for key in VERIFICATION_CHECKLIST):
            raise forms.ValidationError("لا يمكن اعتماد الملكية قبل اجتياز جميع بنود قائمة التحقق.")
        return cleaned


class HandoverForm(StyledFormMixin, forms.Form):
    recipient_name = forms.CharField(label="اسم المستلم كما في الهوية", max_length=120)
    identity_checked = forms.BooleanField(label="تحققت من هوية المستلم ومطابقتها لصاحب المطالبة", required=True)
    handover_datetime = forms.DateTimeField(
        label="تاريخ ووقت التسليم", input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )
    notes = forms.CharField(label="ملاحظات", required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["handover_datetime"].widget.attrs["max"] = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        self.fields["identity_checked"].error_messages["required"] = "يجب التحقق من هوية المستلم قبل التسليم."
        self._style_fields()

    def clean_handover_datetime(self):
        value = self.cleaned_data["handover_datetime"]
        if value > timezone.now() + timedelta(minutes=5):
            raise forms.ValidationError("لا يمكن أن يكون تاريخ التسليم في المستقبل.")
        return value
