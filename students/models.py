from django.conf import settings
from django.db import models
from django.utils import timezone

from core.uploads import private_photo_path
from core.validators import validate_image_upload


class Student(models.Model):
    class Gender(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="student_record",
    )
    student_id = models.CharField(max_length=20, unique=True, blank=True, db_index=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    photo = models.ImageField(
        upload_to=private_photo_path, blank=True, null=True,
        validators=[validate_image_upload],
    )
    school_class = models.ForeignKey(
        "academics.SchoolClass",
        on_delete=models.PROTECT,
        related_name="students",
    )
    parent = models.ForeignKey(
        "accounts.ParentGuardian",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
    )
    admission_date = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["last_name", "first_name"]),
            models.Index(fields=["school_class", "is_active"]),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.student_id})"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.student_id:
            year = (self.admission_date or timezone.localdate()).year
            self.student_id = f"STU-{year}-{self.pk:04d}"
            super().save(update_fields=["student_id"])

    def attendance_rate(self):
        records = self.attendance_records.all()
        total = records.count()
        if not total:
            return None
        present = records.filter(status__in=["PRESENT", "LATE"]).count()
        return round(present * 100 / total, 1)

    @property
    def photo_url(self):
        """Authorised media URL (never a direct /media/ link)."""
        if not self.photo:
            return ""
        from django.urls import reverse
        return reverse("private_media", args=[self.photo.name])

    def average_score(self, published_only=True):
        # Families must never see unpublished marks, including in
        # averages. Staff detail pages may pass published_only=False.
        results = self.results.all()
        if published_only:
            results = results.filter(examination__is_published=True)
        if not results.exists():
            return None
        total = sum(float(r.percentage) for r in results)
        return round(total / results.count(), 1)
