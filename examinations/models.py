from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class GradeRule(models.Model):
    """Configurable grading bands, e.g. A from 80%."""

    grade = models.CharField(max_length=5, unique=True)
    minimum_percentage = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal("0")),
                    MaxValueValidator(Decimal("100"))])
    remark = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["-minimum_percentage"]

    def __str__(self):
        return f"{self.grade} ≥ {self.minimum_percentage}%"


DEFAULT_GRADE_BANDS = [
    (80, "A", "Excellent"), (70, "B", "Very good"), (60, "C", "Good"),
    (50, "D", "Pass"), (40, "E", "Weak pass"), (0, "F", "Fail"),
]


def grade_for_percentage(percentage):
    """Grade band for a percentage, with rules cached briefly.

    Without caching this ran one query per result row. The cache is
    cleared whenever a GradeRule is saved or deleted (see below).
    """
    from django.core.cache import cache

    rules = cache.get("grade_rules")
    if rules is None:
        rules = [(rule.minimum_percentage, rule.grade, rule.remark)
                 for rule in GradeRule.objects.all()]
        cache.set("grade_rules", rules, timeout=300)
    pct = Decimal(str(percentage))
    if rules:
        for minimum, grade, remark in rules:
            if pct >= minimum:
                return grade, remark
        return "F", "Fail"
    for minimum, grade, remark in DEFAULT_GRADE_BANDS:
        if pct >= Decimal(minimum):
            return grade, remark
    return "F", "Fail"


def _clear_grade_rule_cache(sender, **kwargs):
    from django.core.cache import cache

    cache.delete("grade_rules")


from django.db.models.signals import post_delete, post_save

post_save.connect(_clear_grade_rule_cache, sender=GradeRule)
post_delete.connect(_clear_grade_rule_cache, sender=GradeRule)


class Examination(models.Model):
    name = models.CharField(max_length=120)
    term = models.ForeignKey(
        "core.Term", on_delete=models.PROTECT, related_name="examinations"
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    max_marks = models.DecimalField(
        max_digits=6, decimal_places=2, default=Decimal("100"),
        validators=[MinValueValidator(Decimal("1"))],
    )
    is_published = models.BooleanField(default=False, help_text="Publish only after marks are complete and checked; families see published results only.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "term"], name="unique_exam_per_term"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.term})"


class Result(models.Model):
    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="results"
    )
    examination = models.ForeignKey(
        Examination, on_delete=models.CASCADE, related_name="results"
    )
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.PROTECT, related_name="results"
    )
    marks_obtained = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    remarks = models.CharField(max_length=255, blank=True)
    entered_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="results_entered",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student", "subject"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "examination", "subject"],
                name="unique_result_per_subject_exam",
            )
        ]
        indexes = [models.Index(fields=["examination", "subject"])]

    def __str__(self):
        return f"{self.student} {self.subject.code} {self.marks_obtained}"

    @property
    def percentage(self):
        if not self.examination_id or not self.examination.max_marks:
            return Decimal("0")
        return (self.marks_obtained * Decimal("100") / self.examination.max_marks)

    @property
    def grade(self):
        return grade_for_percentage(self.percentage)[0]

    @property
    def grade_remark(self):
        return grade_for_percentage(self.percentage)[1]

    def clean(self):
        if self.examination_id and self.marks_obtained is not None:
            if self.marks_obtained > self.examination.max_marks:
                raise ValidationError(
                    f"Marks cannot exceed the maximum "
                    f"({self.examination.max_marks})."
                )
            if self.marks_obtained < 0:
                raise ValidationError("Marks cannot be negative.")
