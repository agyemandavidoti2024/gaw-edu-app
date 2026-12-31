"""Regression tests for deep-audit finding U07.

A >2 MB real JPEG was accepted as a student photo because the size
validator measured the file after EXIF-strip re-encoding shrank it.
The 2 MB limit must be enforced on the file as submitted, in every
image form: student photo, teacher photo, school logo and hero.
"""
import io
import random

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import SchoolClass
from core.forms import SchoolProfileForm
from core.models import SchoolProfile
from core.validators import MAX_IMAGE_SIZE
from students.forms import StudentForm
from students.models import Student
from teachers.forms import TeacherForm
from teachers.models import Teacher


def oversized_jpeg(name="big.jpg"):
    """A real, valid JPEG larger than 2 MB (random-noise pixels)."""
    from PIL import Image

    rng = random.Random(20261229)
    width, height = 1800, 1350
    image = Image.frombytes(
        "RGB", (width, height), rng.randbytes(width * height * 3))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    data = buffer.getvalue()
    assert len(data) > MAX_IMAGE_SIZE, len(data)
    return SimpleUploadedFile(name, data, content_type="image/jpeg")


def small_jpeg_with_exif(name="small.jpg"):
    from PIL import Image

    buffer = io.BytesIO()
    image = Image.new("RGB", (60, 60), "orange")
    exif = image.getexif()
    exif[0x010F] = "TestCamera"  # Make tag; must be stripped
    image.save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile(
        name, buffer.getvalue(), content_type="image/jpeg")


class UploadSizeLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def _student_data(self):
        return {
            "first_name": "Size", "last_name": "Tester",
            "date_of_birth": "2015-05-05", "gender": "F",
            "email": "", "phone": "", "address": "",
            "school_class": SchoolClass.objects.first().pk,
            "guardian_name": "Typed Guardian",
            "guardian_relationship": "Mother",
            "guardian_phone": "0244000111", "guardian_email": "",
            "admission_date": "2026-09-01", "is_active": "on",
        }

    def test_student_form_rejects_oversized_photo(self):
        form = StudentForm(data=self._student_data(),
                           files={"photo": oversized_jpeg()})
        self.assertFalse(form.is_valid())
        self.assertIn("photo", form.errors)
        self.assertIn("2 MB", str(form.errors["photo"]))

    def test_teacher_form_rejects_oversized_photo(self):
        form = TeacherForm(data={
            "first_name": "Size", "last_name": "Tester",
            "email": "size@example.com", "phone": "0244000111",
            "gender": "F", "qualification": "B.Ed",
            "date_joined": "2026-09-01", "is_active": "on",
        }, files={"photo": oversized_jpeg()})
        self.assertFalse(form.is_valid())
        self.assertIn("photo", form.errors)
        self.assertIn("2 MB", str(form.errors["photo"]))

    def test_school_profile_form_rejects_oversized_logo_and_hero(self):
        profile = SchoolProfile.load()
        base = {
            "name": profile.name, "motto": profile.motto,
            "tagline": "", "introduction": "", "about_text": "",
            "academics_text": "", "admissions_text": "",
            "activities_text": "", "contact_text": "", "address": "",
            "phone": "", "email": "", "website": "",
            "primary_color": "#333333", "accent_color": "#e07b24",
            "admissions_open": "on",
        }
        for field in ("logo", "hero_image"):
            form = SchoolProfileForm(
                data=base, files={field: oversized_jpeg()},
                instance=profile)
            self.assertFalse(form.is_valid(), field)
            self.assertIn(field, form.errors)
            self.assertIn("2 MB", str(form.errors[field]))

    def test_valid_student_photo_accepted_exif_stripped_private(self):
        form = StudentForm(data=self._student_data(),
                           files={"photo": small_jpeg_with_exif()})
        self.assertTrue(form.is_valid(), form.errors)
        cleaned = form.cleaned_data["photo"]
        from PIL import Image

        cleaned.seek(0)
        with Image.open(cleaned) as image:
            self.assertEqual(len(image.getexif()), 0)
        # Private serving unchanged: anonymous cannot fetch the photo.
        student = form.save()
        self.assertTrue(student.photo.name.startswith("students/"))
        url = student.photo_url
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(User.objects.get(username="admin"))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_oversized_upload_via_view_keeps_old_photo(self):
        """End-to-end (audit U07 shape): edit POST with >2 MB photo
        is rejected and the existing photo is unchanged."""
        student = Student.objects.first()
        teacher = Teacher.objects.first()
        self.assertIsNotNone(teacher)
        self.client.force_login(User.objects.get(username="schooladmin"))
        data = self._student_data()
        data.update({
            "first_name": student.first_name,
            "last_name": student.last_name,
            "school_class": student.school_class_id,
        })
        data["photo"] = oversized_jpeg()
        response = self.client.post(
            reverse("students:edit", args=[student.pk]), data)
        self.assertEqual(response.status_code, 200)  # form re-rendered
        self.assertContains(response, "2 MB")
        student.refresh_from_db()
        self.assertFalse(bool(student.photo))
