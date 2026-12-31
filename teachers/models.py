from django.conf import settings
from django.db import models

from core.uploads import private_photo_path
from core.validators import validate_image_upload


class Teacher(models.Model):
    class Gender(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teacher_record",
    )
    staff_id = models.CharField(max_length=20, unique=True, blank=True, db_index=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True)
    qualification = models.CharField(max_length=160, blank=True)
    date_joined = models.DateField(null=True, blank=True)
    photo = models.ImageField(
        upload_to=private_photo_path, blank=True, null=True,
        validators=[validate_image_upload],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [models.Index(fields=["last_name", "first_name"])]

    def __str__(self):
        return f"{self.full_name} ({self.staff_id})"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def photo_url(self):
        if not self.photo:
            return ""
        from django.urls import reverse
        return reverse("private_media", args=[self.photo.name])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.staff_id:
            self.staff_id = f"TCH-{self.pk:04d}"
            super().save(update_fields=["staff_id"])
