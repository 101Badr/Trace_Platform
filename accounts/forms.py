from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from reports.models import CategoryKind
from reports.validators import validate_image_file

from .models import Invitation, Membership, Organization, UserProfile

User = get_user_model()


class StyledFormMixin:
    """Adds design-system classes and sensible autocomplete hints to every widget."""

    def _style_fields(self):
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
                continue
            css = "input"
            if isinstance(widget, forms.Select):
                css = "input select"
            elif isinstance(widget, forms.Textarea):
                css = "input textarea"
                widget.attrs.setdefault("rows", 4)
            widget.attrs["class"] = (widget.attrs.get("class", "") + " " + css).strip()


class LoginForm(StyledFormMixin, AuthenticationForm):
    username = forms.CharField(label="اسم المستخدم أو البريد الإلكتروني", max_length=150)
    password = forms.CharField(label="كلمة المرور", strip=False, widget=forms.PasswordInput)

    error_messages = {
        "invalid_login": "اسم المستخدم أو كلمة المرور غير صحيحة.",
        "inactive": "هذا الحساب غير نشط.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["username"].widget.attrs.update({"autocomplete": "username", "autofocus": True})
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})

    def clean(self):
        # Allow signing in with the e-mail address as well as the username.
        username = self.cleaned_data.get("username", "")
        if "@" in username:
            user = User.objects.filter(email__iexact=username).only("username").first()
            if user:
                self.cleaned_data["username"] = user.username
        return super().clean()


class RegisterForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(label="الاسم الأول", max_length=60)
    last_name = forms.CharField(label="اسم العائلة", max_length=60, required=False)
    email = forms.EmailField(label="البريد الإلكتروني")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email"]
        labels = {"username": "اسم المستخدم"}
        help_texts = {"username": "حروف إنجليزية وأرقام و @/./+/-/_ فقط."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "كلمة المرور"
        self.fields["password2"].label = "تأكيد كلمة المرور"
        self.fields["password1"].help_text = "8 أحرف على الأقل، ولا تكون شائعة أو أرقاماً فقط."
        self.fields["password2"].help_text = ""
        self._style_fields()
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("هذا البريد مسجل مسبقاً. سجّل الدخول بدلاً من ذلك.")
        return email


class ProfileForm(StyledFormMixin, forms.ModelForm):
    first_name = forms.CharField(label="الاسم الأول", max_length=60)
    last_name = forms.CharField(label="اسم العائلة", max_length=60, required=False)
    email = forms.EmailField(label="البريد الإلكتروني")

    class Meta:
        model = UserProfile
        fields = ["phone", "avatar"]
        widgets = {"avatar": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["email"].initial = user.email
        self.order_fields(["first_name", "last_name", "email", "phone", "avatar"])
        self._style_fields()

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "content_type"):
            validate_image_file(avatar)
        return avatar

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("هذا البريد مستخدم في حساب آخر.")
        return email

    def save(self, commit=True):
        profile = super().save(commit=False)
        self.user.first_name = self.cleaned_data["first_name"]
        self.user.last_name = self.cleaned_data["last_name"]
        self.user.email = self.cleaned_data["email"]
        if commit:
            self.user.save(update_fields=["first_name", "last_name", "email"])
            profile.save()
        return profile


class OrganizationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name", "organization_type", "email", "phone", "address", "logo", "allow_member_join"]
        widgets = {"logo": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and hasattr(logo, "content_type"):
            validate_image_file(logo)
        return logo


# Default categories & locations proposed during onboarding, per organization type.
DEFAULT_CATEGORIES = [
    ("حقائب", CategoryKind.BAGS, "backpack"),
    ("هواتف", CategoryKind.PHONES, "smartphone"),
    ("أجهزة إلكترونية", CategoryKind.ELECTRONICS, "laptop"),
    ("سماعات", CategoryKind.AUDIO, "headphones"),
    ("محافظ", CategoryKind.WALLETS, "wallet"),
    ("مفاتيح", CategoryKind.KEYS, "key-round"),
    ("ساعات", CategoryKind.WATCHES, "watch"),
    ("نظارات", CategoryKind.EYEWEAR, "glasses"),
    ("وثائق وبطاقات", CategoryKind.DOCUMENTS, "id-card"),
    ("ملابس", CategoryKind.CLOTHING, "shirt"),
    ("أخرى", CategoryKind.OTHER, "package"),
]

DEFAULT_LOCATIONS = {
    Organization.OrganizationType.AIRPORT: ["صالة الوصول", "صالة المغادرة", "البوابة B2", "منطقة استلام الأمتعة", "مكتب المفقودات"],
    Organization.OrganizationType.UNIVERSITY: ["المبنى الرئيسي", "المكتبة المركزية", "القاعات الدراسية", "مواقف السيارات", "مكتب المفقودات"],
    Organization.OrganizationType.HOTEL: ["الاستقبال", "المطعم", "الردهة", "المسبح", "مكتب الأمانات"],
    Organization.OrganizationType.HOSPITAL: ["الطوارئ", "العيادات الخارجية", "غرف التنويم", "الصيدلية", "مكتب الأمن"],
    Organization.OrganizationType.SCHOOL: ["الفصول", "الساحة", "المقصف", "الصالة الرياضية", "مكتب الإدارة"],
    Organization.OrganizationType.MALL: ["المدخل الرئيسي", "منطقة المطاعم", "مواقف السيارات", "دورات المياه", "مكتب خدمة العملاء"],
    Organization.OrganizationType.TRANSIT: ["الرصيف 1", "الرصيف 2", "صالة الانتظار", "شباك التذاكر", "مكتب المفقودات"],
    Organization.OrganizationType.EVENTS: ["البوابة الرئيسية", "المسرح", "منطقة المعارض", "منطقة الطعام", "مكتب الخدمات"],
    Organization.OrganizationType.OTHER: ["المدخل", "الاستقبال", "مكتب المفقودات"],
}


class OnboardingOrganizationForm(OrganizationForm):
    """Steps 1–2 of onboarding (organization data & type) + step 3 presets."""

    categories = forms.MultipleChoiceField(
        label="الفئات الأساسية", required=False, widget=forms.CheckboxSelectMultiple,
        choices=[(name, name) for name, _kind, _icon in DEFAULT_CATEGORIES],
        initial=[name for name, _kind, _icon in DEFAULT_CATEGORIES],
    )
    locations_text = forms.CharField(
        label="المواقع الأساسية (موقع في كل سطر)", required=False, widget=forms.Textarea(attrs={"rows": 5}),
        help_text="يمكنك تعديلها لاحقاً من صفحة المواقع.",
    )

    class Meta(OrganizationForm.Meta):
        fields = ["name", "organization_type", "email", "phone", "address"]

    def clean_locations_text(self):
        lines = [line.strip() for line in self.cleaned_data.get("locations_text", "").splitlines()]
        unique = list(dict.fromkeys(line[:120] for line in lines if line))
        if len(unique) > 30:
            raise forms.ValidationError("الحد الأقصى 30 موقعاً في الإعداد الأولي.")
        return unique


class JoinOrganizationForm(StyledFormMixin, forms.Form):
    join_code = forms.CharField(label="رمز انضمام المؤسسة", max_length=12)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["join_code"].widget.attrs.update({"dir": "ltr", "autocomplete": "off", "placeholder": "مثال: K7QH2MZP"})

    def clean_join_code(self):
        code = self.cleaned_data["join_code"].strip().upper()
        organization = Organization.objects.filter(join_code=code, is_active=True, allow_member_join=True).first()
        if organization is None:
            raise forms.ValidationError("الرمز غير صحيح أو أن المؤسسة لا تقبل الانضمام المفتوح.")
        self.organization = organization
        return code


class InvitationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Invitation
        fields = ["email", "role"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class MembershipRoleForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Membership
        fields = ["role", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
