from django import forms
from django.core.exceptions import ValidationError

from .models import Examination, GradeRule


class ExaminationForm(forms.ModelForm):
    class Meta:
        model = Examination
        fields = ["name", "term", "start_date", "end_date", "max_marks", "is_published"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end < start:
            raise ValidationError("End date cannot be before start date.")
        max_marks = cleaned.get("max_marks")
        if self.instance.pk and max_marks is not None:
            highest = self.instance.results.order_by("-marks_obtained").values_list("marks_obtained", flat=True).first()
            if highest is not None and max_marks < highest:
                raise ValidationError(f"Maximum marks cannot be below the highest mark already entered ({highest}).")
        return cleaned


class GradeRuleForm(forms.ModelForm):
    class Meta:
        model = GradeRule
        fields = ["grade", "minimum_percentage", "remark"]
