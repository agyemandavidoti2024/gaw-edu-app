from django.conf import settings
from django.db import models


class Profile(models.Model):
    """Role attached to a Django user. Passwords are hashed by Django auth."""

    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Administrator"
        SCHOOL_ADMIN = "SCHOOL_ADMIN", "School Administrator"
        TEACHER = "TEACHER", "Teacher"
        STUDENT = "STUDENT", "Student"
        PARENT = "PARENT", "Parent/Guardian"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=Role.choices, db_index=True)
    phone = models.CharField(max_length=30, blank=True)
    # Set for sample/temporary passwords. Enforced by middleware
    # in production (or FORCE_PASSWORD_CHANGE=true); local demo
    # presentation logins are not interrupted.
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__username"]

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"

    @property
    def is_admin(self):
        return self.role in {self.Role.SUPER_ADMIN, self.Role.SCHOOL_ADMIN} or self.user.is_superuser

    @property
    def is_super_admin(self):
        return self.role == self.Role.SUPER_ADMIN or self.user.is_superuser


class ParentGuardian(models.Model):
    RELATIONSHIP_CHOICES = [
        ("Mother", "Mother"), ("Father", "Father"),
        ("Guardian", "Guardian"), ("Grandparent", "Grandparent"),
        ("Aunt", "Aunt"), ("Uncle", "Uncle"), ("Other", "Other"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="parent_record",
    )
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    relationship = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30)
    address = models.CharField(max_length=255, blank=True)
    occupation = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [models.Index(fields=["last_name", "first_name"])]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"
