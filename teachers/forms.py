from django import forms

from core.uploads import strip_exif
from core.validators import validate_submitted_image_size
from django.core.files.uploadedfile import UploadedFile

from .models import Teacher


class TeacherForm(forms.ModelForm):
    class Meta:
        model = Teacher
        fields = [
            "first_name", "last_name", "email", "phone", "gender",
            "qualification", "date_joined", "photo", "is_active",
        ]
        widgets = {"date_joined": forms.DateInput(attrs={"type": "date"})}

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if isinstance(photo, UploadedFile):
            validate_submitted_image_size(photo)
            return strip_exif(photo)
        return photo
