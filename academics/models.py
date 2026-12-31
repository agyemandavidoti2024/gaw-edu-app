from django.core.exceptions import ValidationError
from django.db import models


class SchoolClass(models.Model):
    """One class/stream, e.g. Basic 1A, JHS 2B or SHS 3A.

    ``level`` is the overall order from Basic 1 (1) to SHS 3 (12), so
    class lists always run in school order. ``stage`` groups classes
    into Lower Primary, Upper Primary, JHS and SHS.
    """

    class Stage(models.TextChoices):
        LOWER_PRIMARY = "LOWER_PRIMARY", "Lower Primary (Basic 1-3)"
        UPPER_PRIMARY = "UPPER_PRIMARY", "Upper Primary (Basic 4-6)"
        JUNIOR_HIGH = "JUNIOR_HIGH", "Junior High School (JHS 1-3)"
        SENIOR_HIGH = "SENIOR_HIGH", "Senior High School (SHS 1-3)"

    # Level ranges for each stage: Basic 1-6, then JHS 1-3, then SHS 1-3.
    STAGE_LEVELS = {
        Stage.LOWER_PRIMARY: (1, 3),
        Stage.UPPER_PRIMARY: (4, 6),
        Stage.JUNIOR_HIGH: (7, 9),
        Stage.SENIOR_HIGH: (10, 12),
    }

    name = models.CharField(
        max_length=60, help_text="e.g. Basic 1, JHS 2 or SHS 3")
    stream = models.CharField(
        max_length=20, blank=True,
        help_text="Stream, e.g. A or B. Leave blank if there is one class.")
    stage = models.CharField(
        max_length=20, choices=Stage.choices, default=Stage.LOWER_PRIMARY)
    level = models.PositiveSmallIntegerField(
        default=1,
        help_text="Order: 1 = Basic 1, 6 = Basic 6, 7 = JHS 1, 12 = SHS 3")
    capacity = models.PositiveSmallIntegerField(default=40)
    room = models.CharField(max_length=40, blank=True)
    class_teacher = models.ForeignKey(
        "teachers.Teacher",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="classes_in_charge",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["level", "name", "stream"]
        verbose_name = "School class"
        verbose_name_plural = "School classes"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "stream"], name="unique_class_name_stream"
            )
        ]

    def __str__(self):
        return f"{self.name}{self.stream}".strip()

    @property
    def display_name(self):
        return str(self)

    @property
    def stage_order(self):
        return list(self.Stage.values).index(self.stage)

    @classmethod
    def stage_for_level(cls, level):
        for stage, (low, high) in cls.STAGE_LEVELS.items():
            if low <= level <= high:
                return stage
        return None

    def clean(self):
        if self.capacity and self.capacity < 1:
            raise ValidationError("Capacity must be at least 1.")
        expected_stage = self.stage_for_level(self.level or 0)
        if expected_stage is None:
            raise ValidationError(
                {"level": "Use a level from 1 (Basic 1) to 12 (SHS 3)."})
        if self.stage != expected_stage:
            raise ValidationError(
                {"stage": "This stage does not match the level. "
                          f"Level {self.level} belongs to "
                          f"{self.Stage(expected_stage).label}."})


class Subject(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=20, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class ClassSubject(models.Model):
    """A subject taught to a class by a teacher (teacher assignment)."""

    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, related_name="class_subjects"
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE, related_name="class_subjects"
    )
    teacher = models.ForeignKey(
        "teachers.Teacher",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teaching_assignments",
    )
    periods_per_week = models.PositiveSmallIntegerField(default=3)

    class Meta:
        ordering = ["school_class", "subject"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "subject"],
                name="unique_subject_per_class",
            )
        ]
        indexes = [models.Index(fields=["teacher", "school_class"])]

    def __str__(self):
        teacher = self.teacher.full_name if self.teacher else "Unassigned"
        return f"{self.subject.name} – {self.school_class} – {teacher}"


class Enrollment(models.Model):
    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="enrollments"
    )
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="enrollments"
    )
    academic_year = models.ForeignKey(
        "core.AcademicYear", on_delete=models.PROTECT, related_name="enrollments"
    )
    enrolled_on = models.DateField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["academic_year", "school_class", "student"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=models.Q(is_active=True),
                name="one_active_enrollment_per_year",
            )
        ]

    def __str__(self):
        return f"{self.student} in {self.school_class} ({self.academic_year})"
