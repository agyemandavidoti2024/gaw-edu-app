from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.validators import validate_image_upload


class AcademicYear(models.Model):
    name = models.CharField(max_length=20, unique=True, help_text="e.g. 2025/2026")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"],
                condition=models.Q(is_current=True),
                name="only_one_current_academic_year"),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError("End date must be after the start date.")


class Term(models.Model):
    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.CASCADE, related_name="terms"
    )
    name = models.CharField(max_length=40, help_text="e.g. Term 1")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["academic_year", "start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "name"], name="unique_term_per_year"
            ),
            models.UniqueConstraint(
                fields=["is_current"],
                condition=models.Q(is_current=True),
                name="only_one_current_term"),
        ]

    def __str__(self):
        return f"{self.academic_year} – {self.name}"

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError("End date must be after the start date.")


class AuditLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=120, db_index=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"


def log_audit(user, action, details=""):
    AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        details=details,
    )


import re


class SchoolProfile(models.Model):
    """Configurable public identity for the school (single record).

    Contact fields start empty on purpose: the public site hides empty
    fields instead of showing invented details. An authorised Super
    Administrator edits this record in School Settings.
    """

    name = models.CharField(max_length=160, default="G.A.W School")
    motto = models.CharField(max_length=200, blank=True, default="Learn, Grow, Succeed")
    tagline = models.CharField(
        max_length=220, blank=True,
        default="Learning, character and community — managed in one place.",
    )
    introduction = models.TextField(
        blank=True,
        default=(
            "Welcome to G.A.W School, our school's online home for "
            "learning information, admissions enquiries and the secure "
            "portal for students, parents, teachers and administrators."
        ),
    )
    about_text = models.TextField(
        blank=True,
        default=(
            "This page can be updated by the school office with the "
            "school's story, values and leadership message."
        ),
    )
    academics_text = models.TextField(
        blank=True,
        default=(
            "G.A.W School runs from Basic 1 to SHS 3: Lower Primary "
            "(Basic 1-3), Upper Primary (Basic 4-6), Junior High School "
            "(JHS 1-3) and Senior High School (SHS 1-3)."
        ),
    )
    admissions_text = models.TextField(
        blank=True,
        default=(
            "Admissions enquiries are welcome for classes from Basic 1 "
            "to SHS 3. Send an enquiry below and the school office will "
            "respond with the next steps."
        ),
    )
    activities_text = models.TextField(
        blank=True,
        default=(
            "School life includes classroom learning, assessment, "
            "guidance and co-curricular activities arranged by the school. "
            "Details published by the school office will appear in "
            "News & Events."
        ),
    )
    contact_text = models.TextField(
        blank=True,
        default="Send us a message using the form and the school office will respond.",
    )
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to="school/", blank=True, null=True,
                            validators=[validate_image_upload])
    hero_image = models.ImageField(
        upload_to="school/", blank=True, null=True,
        validators=[validate_image_upload],
        help_text="Optional homepage photo supplied by the school.",
    )
    primary_color = models.CharField(max_length=7, default="#3b3230")
    accent_color = models.CharField(max_length=7, default="#f0a13c")
    admissions_open = models.BooleanField(default=True)
    # Presentation mode (default): applicants log in immediately.
    # Production mode: account stays inactive until admin confirms.
    admissions_require_approval = models.BooleanField(
        default=False,
        help_text="If on, new applicants cannot log in until an "
                  "administrator confirms admission (recommended "
                  "for real school use). Off keeps the presentation "
                  "flow: apply, log in immediately, admin confirms.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "School profile"
        verbose_name_plural = "School profile"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1  # singleton
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # the profile record must always exist

    def clean(self):
        for field in ("primary_color", "accent_color"):
            value = getattr(self, field) or ""
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise ValidationError({field: "Use a hex colour such as #3b3230."})

    @classmethod
    def load(cls):
        profile, _ = cls.objects.get_or_create(pk=1)
        return profile


class PublicEnquiry(models.Model):
    """Admissions and contact enquiries submitted from the public site."""

    class Kind(models.TextChoices):
        ADMISSIONS = "ADMISSIONS", "Admissions enquiry"
        CONTACT = "CONTACT", "Contact enquiry"

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        HANDLED = "HANDLED", "Handled"
        ENROLLED = "ENROLLED", "Admitted / confirmed"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    # For admissions applications: the child being applied for. The
    # guardian's name stays in full_name below, with email/phone.
    student_first_name = models.CharField(max_length=80, blank=True)
    student_last_name = models.CharField(max_length=80, blank=True)
    full_name = models.CharField(max_length=120)
    guardian_relationship = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    preferred_class = models.CharField(
        max_length=120, blank=True,
        help_text="For admissions: class or level being applied for.",
    )
    message = models.TextField(max_length=2000)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NEW, db_index=True
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="handled_enquiries",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    # Set once an admissions application has been turned into a student
    # record; also prevents the same application being enrolled twice.
    enrolled_student = models.ForeignKey(
        "students.Student", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="admissions_enquiries",
    )
    decision_reason = models.TextField(blank=True)
    # Normalised duplicate guard for admissions (name|class|phone).
    # The conditional unique constraint below makes concurrent
    # duplicate applications fail at the database, not just in code.
    duplicate_key = models.CharField(max_length=255, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Public enquiries"
        constraints = [
            models.UniqueConstraint(
                fields=["duplicate_key"],
                condition=models.Q(
                    kind="ADMISSIONS", status__in=["NEW", "ENROLLED"])
                & ~models.Q(duplicate_key=""),
                name="unique_active_application"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} from {self.full_name}"

    @property
    def student_name(self):
        return f"{self.student_first_name} {self.student_last_name}".strip()
