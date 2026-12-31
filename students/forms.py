from django import forms
from django.utils import timezone

from accounts.models import ParentGuardian

from .enrolment import get_or_create_guardian
from core.uploads import strip_exif
from core.validators import validate_submitted_image_size
from django.core.files.uploadedfile import UploadedFile

from .models import Student


class StudentForm(forms.ModelForm):
    """Register or edit a student, typing the guardian's details.

    The parent/guardian name is always typed in — never chosen from a
    dropdown of existing parents, which would expose other families'
    names. Saving creates (or safely reuses) the ParentGuardian
    record behind the scenes. See students/enrolment.py.
    """

    guardian_name = forms.CharField(
        max_length=120,
        label="Parent / guardian full name (type the name)")
    guardian_relationship = forms.ChoiceField(
        choices=[("", "Choose relationship")]
        + ParentGuardian.RELATIONSHIP_CHOICES,
        label="Relationship to student")
    guardian_phone = forms.CharField(
        max_length=30, label="Parent / guardian phone")
    guardian_email = forms.EmailField(
        required=False, label="Parent / guardian email (optional)")

    class Meta:
        model = Student
        fields = [
            "first_name", "last_name", "date_of_birth", "gender", "email",
            "phone", "address", "photo", "school_class",
            "guardian_name", "guardian_relationship", "guardian_phone",
            "guardian_email", "admission_date", "is_active",
        ]
        labels = {
            "school_class": "Class",
            "is_active": "Active student",
        }
        help_texts = {
            "school_class": "Choose the student's class, e.g. Basic 6A or JHS 1A.",
            "admission_date": "Defaults to today.",
        }
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "admission_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Editing: prefill the typed guardian fields from the record.
        guardian = getattr(self.instance, "parent", None)
        if guardian:
            self.fields["guardian_name"].initial = guardian.full_name
            self.fields["guardian_relationship"].initial = (
                guardian.relationship or "")
            self.fields["guardian_phone"].initial = guardian.phone
            self.fields["guardian_email"].initial = guardian.email

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if isinstance(photo, UploadedFile):
            # Check the submitted size BEFORE stripping EXIF, which
            # re-encodes and can shrink an oversized file under the
            # limit (deep audit U07).
            validate_submitted_image_size(photo)
            # Strip EXIF/GPS metadata from personal photos on upload.
            return strip_exif(photo)
        return photo

    def clean(self):
        cleaned = super().clean()
        school_class = cleaned.get("school_class")
        if school_class and cleaned.get("is_active", True):
            others = school_class.students.filter(is_active=True)
            if self.instance.pk:
                others = others.exclude(pk=self.instance.pk)
            already_here = bool(
                self.instance.pk
                and self.instance.school_class_id == school_class.pk
                and self.instance.is_active)
            if not already_here and others.count() >= school_class.capacity:
                raise forms.ValidationError(
                    f"{school_class} is full (capacity "
                    f"{school_class.capacity}). Choose another class "
                    "or increase the capacity first.")
        return cleaned

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        if dob and dob > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob

    def clean_admission_date(self):
        admission = self.cleaned_data.get("admission_date")
        if admission and admission > timezone.localdate():
            raise forms.ValidationError("Admission date cannot be in the future.")
        return admission

    def save(self, commit=True):
        student = super().save(commit=False)
        data = self.cleaned_data
        current = student.parent if student.parent_id else None
        if (current
                and current.full_name.lower()
                == data["guardian_name"].strip().lower()
                and current.phone == data["guardian_phone"].strip()):
            # Same guardian: update their details in place. This keeps
            # any linked parent login (e.g. parent1) working.
            current.relationship = data["guardian_relationship"]
            current.email = data["guardian_email"] or current.email
            current.save(update_fields=["relationship", "email", "updated_at"])
            student.parent = current
        else:
            # A different guardian was typed: create/reuse that record
            # and link the student to it, leaving the old guardian
            # (and any login) untouched for other children.
            student.parent = get_or_create_guardian(
                data["guardian_name"], data["guardian_relationship"],
                data["guardian_phone"], data["guardian_email"])
        if commit:
            student.save()
            self.save_m2m()
        return student


class StudentLoginForm(forms.Form):
    """Optional automatic portal login for a newly registered student.

    The username comes from the student's admission number and a
    temporary password is generated by the system and shown to the
    administrator once (see students/enrolment.py).
    """

    create_login = forms.BooleanField(
        required=False, initial=True,
        label="Create a student portal login",
        help_text=(
            "The system generates the username and a temporary "
            "password, shown once after saving so you can give them "
            "to the student."),
    )
