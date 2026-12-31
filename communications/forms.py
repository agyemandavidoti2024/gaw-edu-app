from django import forms

from .models import Announcement


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "body", "audience", "category", "is_published", "is_public", "event_date"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5}), "event_date": forms.DateInput(attrs={"type": "date"})}
        help_texts = {
            "is_public": "Only announcements for everyone can appear "
                         "on the public website.",
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_public") and cleaned.get("audience") != "ALL":
            raise forms.ValidationError(
                "Only an announcement for everyone (audience: All) "
                "can be shown on the public website.")
        return cleaned
