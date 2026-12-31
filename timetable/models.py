from django.core.exceptions import ValidationError
from django.db import models


class TimetableEntry(models.Model):
    class Day(models.TextChoices):
        MONDAY = "MON", "Monday"
        TUESDAY = "TUE", "Tuesday"
        WEDNESDAY = "WED", "Wednesday"
        THURSDAY = "THU", "Thursday"
        FRIDAY = "FRI", "Friday"
        SATURDAY = "SAT", "Saturday"

    school_class = models.ForeignKey(
        "academics.SchoolClass", on_delete=models.CASCADE,
        related_name="timetable_entries",
    )
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.PROTECT,
        related_name="timetable_entries",
    )
    teacher = models.ForeignKey(
        "teachers.Teacher", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="timetable_entries",
    )
    day = models.CharField(max_length=3, choices=Day.choices, db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    room = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["day", "start_time", "school_class"]
        indexes = [models.Index(fields=["day", "start_time"])]

    def __str__(self):
        return (
            f"{self.get_day_display()} {self.start_time:%H:%M} "
            f"{self.school_class} {self.subject.code}"
        )

    def _overlaps(self, queryset):
        return queryset.filter(
            day=self.day,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).exclude(pk=self.pk)

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError("End time must be after the start time.")
        if not (self.day and self.start_time and self.end_time):
            return
        base = TimetableEntry.objects.all()
        if self.school_class_id and self._overlaps(
            base.filter(school_class_id=self.school_class_id)
        ).exists():
            raise ValidationError("This class already has a lesson at that time.")
        if self.teacher_id and self._overlaps(
            base.filter(teacher_id=self.teacher_id)
        ).exists():
            raise ValidationError("This teacher already has a lesson at that time.")
        if self.room and self._overlaps(base.filter(room__iexact=self.room)).exists():
            raise ValidationError("This room is already booked at that time.")
