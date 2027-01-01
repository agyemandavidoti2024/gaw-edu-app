from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        EXCUSED = "EXCUSED", "Excused"

    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    school_class = models.ForeignKey(
        "academics.SchoolClass", on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, help_text="Present, Absent, Late or Excused (approved absence).")
    remarks = models.CharField(max_length=255, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="attendance_marked",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "student"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "date"], name="unique_attendance_per_day"
            )
        ]
        indexes = [models.Index(fields=["school_class", "date", "status"])]

    def __str__(self):
        return f"{self.student} {self.date} {self.status}"

    def clean(self):
        if self.student_id and self.school_class_id:
            if self.student.school_class_id != self.school_class_id:
                raise ValidationError(
                    "The student does not belong to the selected class."
                )
