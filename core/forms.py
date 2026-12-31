import re

from django import forms

from django.core.files.uploadedfile import UploadedFile

from .models import AcademicYear, PublicEnquiry, SchoolProfile, Term
from .validators import validate_submitted_image_size


class SchoolProfileForm(forms.ModelForm):
    class Meta:
        model = SchoolProfile
        fields = [
            "name", "motto", "tagline", "introduction", "about_text",
            "academics_text", "admissions_text", "activities_text",
            "contact_text", "address", "phone", "email", "website",
            "logo", "hero_image", "primary_color", "accent_color", "admissions_open",
            "admissions_require_approval",
        ]
        widgets = {
            "introduction": forms.Textarea(attrs={"rows": 4}),
            "about_text": forms.Textarea(attrs={"rows": 5}),
            "academics_text": forms.Textarea(attrs={"rows": 4}),
            "admissions_text": forms.Textarea(attrs={"rows": 4}),
            "activities_text": forms.Textarea(attrs={"rows": 4}),
            "contact_text": forms.Textarea(attrs={"rows": 3}),
            "primary_color": forms.TextInput(attrs={"type": "color"}),
            "accent_color": forms.TextInput(attrs={"type": "color"}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if isinstance(logo, UploadedFile):
            validate_submitted_image_size(logo)
        return logo

    def clean_hero_image(self):
        hero = self.cleaned_data.get("hero_image")
        if isinstance(hero, UploadedFile):
            validate_submitted_image_size(hero)
        return hero


class PublicEnquiryForm(forms.ModelForm):
    # Honeypot: real visitors never see or fill this field.
    website_url = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = PublicEnquiry
        fields = ["full_name", "email", "phone", "subject",
                  "preferred_class", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}
        labels = {
            "full_name": "Your full name",
            "preferred_class": "Class / level applying for (admissions only)",
        }

    def clean_phone(self):
        """Normalise Ghana phone numbers so duplicates cannot hide
        behind different formats (0244..., +233244..., spaces)."""
        phone = re.sub(r"[\s\-()]", "", self.cleaned_data.get("phone") or "")
        if phone.startswith("+233"):
            phone = "0" + phone[4:]
        elif phone.startswith("233") and len(phone) == 12:
            phone = "0" + phone[3:]
        if phone and not re.fullmatch(r"0\d{9}", phone):
            raise forms.ValidationError(
                "Enter a valid Ghana phone number, e.g. 0244 123 456.")
        return phone

    def clean_website_url(self):
        if self.cleaned_data.get("website_url"):
            raise forms.ValidationError("Your enquiry could not be submitted.")
        return ""


def _check_date_order(form):
    cleaned = form.cleaned_data
    start, end = cleaned.get("start_date"), cleaned.get("end_date")
    if start and end and end < start:
        raise forms.ValidationError(
            "End date cannot be before start date.")
    return cleaned


class AcademicYearForm(forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date", "is_current"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        super().clean()
        return _check_date_order(self)


class TermForm(forms.ModelForm):
    class Meta:
        model = Term
        fields = ["academic_year", "name", "start_date", "end_date", "is_current"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        super().clean()
        return _check_date_order(self)


# Class levels a family can apply for on the public admissions page.
# The administrator chooses the actual class/stream when enrolling.
CLASS_LEVEL_CHOICES = [
    ("Basic 1", "Basic 1"), ("Basic 2", "Basic 2"),
    ("Basic 3", "Basic 3"), ("Basic 4", "Basic 4"),
    ("Basic 5", "Basic 5"), ("Basic 6", "Basic 6"),
    ("JHS 1", "JHS 1"), ("JHS 2", "JHS 2"), ("JHS 3", "JHS 3"),
    ("SHS 1", "SHS 1"), ("SHS 2", "SHS 2"), ("SHS 3", "SHS 3"),
]


class AdmissionsApplicationForm(PublicEnquiryForm):
    """Public admissions application: student + guardian details.

    Saved as a PublicEnquiry for the school office to review. No
    internal school data is shown on, or accepted from, this form
    beyond what the family types in.
    """

    preferred_class = forms.ChoiceField(
        choices=[("", "Choose a class / level")] + CLASS_LEVEL_CHOICES,
        label="Class / level applying for",
    )

    class Meta(PublicEnquiryForm.Meta):
        fields = ["student_first_name", "student_last_name",
                  "preferred_class", "full_name", "guardian_relationship",
                  "phone", "email", "message"]
        labels = {
            "student_first_name": "Student first name",
            "student_last_name": "Student last name",
            "full_name": "Parent / guardian full name (type the name)",
            "guardian_relationship": "Relationship to student",
            "email": "Parent / guardian email (optional)",
            "phone": "Parent / guardian phone",
            "message": "Message for the school office",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Guardian phone is required for an application (the office
        # must be able to reach the family), unlike a contact enquiry.
        self.fields["phone"].required = True
        self.fields["email"].required = False
        self.fields["message"].required = False
        from accounts.models import ParentGuardian

        self.fields["guardian_relationship"] = forms.ChoiceField(
            choices=[("", "Choose relationship")]
            + ParentGuardian.RELATIONSHIP_CHOICES,
            label="Relationship to student")


class EnrolStudentForm(forms.Form):
    """Administrator confirms an application and enrols the student.

    Prefilled from the public application; the administrator confirms
    the names/guardian and chooses the actual class and stream.
    """

    student_first_name = forms.CharField(max_length=80, label="Student first name")
    student_last_name = forms.CharField(max_length=80, label="Student last name")
    gender = forms.ChoiceField(
        choices=[("", "Not specified"), ("F", "Female"),
                 ("M", "Male"), ("O", "Other")],
        required=False,
    )
    date_of_birth = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}))
    school_class = forms.ModelChoiceField(
        queryset=None, label="Enrol into class",
        help_text="Choose the actual class and stream, e.g. JHS 1A.",
    )
    guardian_name = forms.CharField(
        max_length=120, label="Parent / guardian full name (type the name)")
    guardian_relationship = forms.ChoiceField(choices=[], label="Relationship to student")
    guardian_phone = forms.CharField(max_length=30, label="Guardian phone")
    guardian_email = forms.EmailField(required=False, label="Guardian email (optional)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from academics.models import SchoolClass

        self.fields["school_class"].queryset = (
            SchoolClass.objects.filter(is_active=True)
            .order_by("level", "stream"))
        from accounts.models import ParentGuardian

        self.fields["guardian_relationship"].choices = (
            [("", "Choose relationship")]
            + ParentGuardian.RELATIONSHIP_CHOICES)

    def clean_date_of_birth(self):
        from django.utils import timezone

        dob = self.cleaned_data.get("date_of_birth")
        if dob and dob > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob
