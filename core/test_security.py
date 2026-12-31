"""Security regression tests from the 2026-12-28 audit.

Each test proves a fix in docs/security-audit.md: rate limits,
admissions-open/capacity enforcement, CSV formula injection,
teacher scoping, upload validation, headers, malformed parameters,
login throttling and password validation.
"""
import io

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import SchoolClass
from communications.forms import AnnouncementForm
from communications.models import Announcement
from core.models import SchoolProfile
from core.validators import validate_image_upload
from reports.views import _safe_cell
from students.models import Student


class SecurityFixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def setUp(self):
        cache.clear()

    def _apply(self, first="Test", last="Applicant", phone="0244999888",
               level="JHS 1"):
        return self.client.post(reverse("core:admissions"), {
            "student_first_name": first, "student_last_name": last,
            "preferred_class": level, "full_name": "Typed Guardian",
            "guardian_relationship": "Mother", "phone": phone,
            "email": "", "message": "", "website_url": "",
        })

    def test_application_success_page_is_no_store(self):
        response = self._apply()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertTrue(Student.objects.filter(
            first_name="Test", last_name="Applicant").exists())

    def test_admissions_closed_rejects_application(self):
        profile = SchoolProfile.load()
        profile.admissions_open = False
        profile.save()
        try:
            response = self._apply(first="Closed")
            self.assertContains(response, "Admissions applications are closed")
            self.assertFalse(Student.objects.filter(first_name="Closed").exists())
        finally:
            profile.admissions_open = True
            profile.save()

    def test_full_class_rejects_application(self):
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        original = jhs_1.capacity
        jhs_1.capacity = jhs_1.students.filter(is_active=True).count()
        jhs_1.save(update_fields=["capacity"])
        try:
            response = self._apply(first="Overflow")
            self.assertContains(response, "is full")
            self.assertFalse(Student.objects.filter(
                first_name="Overflow").exists())
        finally:
            jhs_1.capacity = original
            jhs_1.save(update_fields=["capacity"])

    def test_phone_formats_cannot_bypass_duplicate_guard(self):
        self._apply(phone="0244 999 888")
        response = self._apply(phone="+233244999888")
        self.assertContains(response, "already exists")
        self.assertEqual(Student.objects.filter(
            first_name="Test", last_name="Applicant").count(), 1)

    def test_invalid_phone_rejected(self):
        response = self._apply(phone="123")
        self.assertContains(response, "valid Ghana phone number")
        self.assertFalse(Student.objects.filter(
            first_name="Test", last_name="Applicant").exists())

    def test_application_rate_limit_by_ip(self):
        from core.ratelimit import record_attempt

        for _ in range(20):
            record_attempt("application-ip", "127.0.0.1", 3600)
        response = self._apply(first="RateBlocked", phone="0244999010")
        self.assertContains(response, "Too many applications")
        self.assertFalse(Student.objects.filter(
            first_name="RateBlocked").exists())

    def test_login_throttling_after_repeated_failures(self):
        url = reverse("accounts:login")
        for _ in range(10):
            self.client.post(url, {"username": "admin", "password": "wrong"})
        response = self.client.post(
            url, {"username": "admin", "password": "wrong"})
        self.assertContains(response, "Too many failed sign-in attempts")

    def test_csv_formula_cells_are_neutralised(self):
        self.assertEqual(_safe_cell("=2+2"), "'=2+2")
        self.assertEqual(_safe_cell("  @SUM(A1)"), "'  @SUM(A1)")
        self.assertEqual(_safe_cell("Abena"), "Abena")
        self.client.force_login(User.objects.get(username="admin"))
        Student.objects.create(
            first_name="=HYPERLINK(1)", last_name="Csv",
            school_class=SchoolClass.objects.get(name="JHS 1", stream="A"))
        response = self.client.get(
            reverse("reports:students") + "?format=csv")
        body = response.content.decode()
        self.assertIn("'=HYPERLINK(1)", body)
        self.assertIn("charset=utf-8", response["Content-Type"])

    def test_teacher_cannot_open_other_class_roster(self):
        teacher = User.objects.get(username="teacher1")
        own_ids = set(teacher.teacher_record.teaching_assignments
                      .values_list("school_class_id", flat=True))
        own_ids.update(teacher.teacher_record.classes_in_charge
                       .values_list("id", flat=True))
        other = SchoolClass.objects.exclude(id__in=own_ids).first()
        self.client.force_login(teacher)
        response = self.client.get(
            reverse("academics:class_detail", args=[other.pk]))
        self.assertEqual(response.status_code, 404)

    def test_teacher_directory_hides_other_teachers_contact(self):
        self.client.force_login(User.objects.get(username="teacher1"))
        response = self.client.get(reverse("teachers:list"))
        # Seeded teacher phones are all the same sample number; the
        # list must not render contact columns for a teacher.
        self.assertNotContains(response, "0244000000")

    def test_public_news_never_shows_teachers_only_announcement(self):
        Announcement.objects.create(
            title="Staff room secret", body="Internal only",
            audience="TEACHERS", is_published=True, is_public=True)
        response = self.client.get(reverse("core:news_events"))
        self.assertNotContains(response, "Staff room secret")
        form = AnnouncementForm(data={
            "title": "X", "body": "Y", "audience": "TEACHERS",
            "category": "GENERAL", "is_published": "on",
            "is_public": "on", "event_date": ""})
        self.assertFalse(form.is_valid())

    def test_upload_validator_rejects_fake_and_mismatched_images(self):
        fake = SimpleUploadedFile(
            "photo.png", b"not an image", content_type="image/png")
        with self.assertRaises(ValidationError):
            validate_image_upload(fake)
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (10, 10), "red").save(buffer, format="PNG")
        mismatched = SimpleUploadedFile(
            "photo.jpg", buffer.getvalue(), content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_image_upload(mismatched)
        good = SimpleUploadedFile(
            "photo.png", buffer.getvalue(), content_type="image/png")
        validate_image_upload(good)  # must not raise

    def test_security_headers_present(self):
        response = self.client.get(reverse("core:home"))
        self.assertIn("default-src 'self'",
                      response["Content-Security-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")

    def test_malformed_parameters_do_not_500(self):
        self.client.force_login(User.objects.get(username="admin"))
        for url in [
            reverse("examinations:results") + "?examination=abc&class=xyz",
            reverse("attendance:list") + "?class=abc&date=not-a-date",
            reverse("timetable:view") + "?class=abc",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_nan_marks_rejected_not_500(self):
        self.client.force_login(User.objects.get(username="admin"))
        from academics.models import ClassSubject
        from examinations.models import Examination

        assignment = ClassSubject.objects.first()
        examination = Examination.objects.first()
        student = assignment.school_class.students.first()
        response = self.client.post(reverse("examinations:enter_marks"), {
            "examination": examination.pk, "assignment": assignment.pk,
            f"mark_{student.id}": "NaN",
        })
        self.assertEqual(response.status_code, 302)

    def test_weak_admin_created_password_rejected(self):
        from accounts.forms import CreateLoginForm

        form = CreateLoginForm(data={
            "username": "newparent", "password": "password"})
        self.assertFalse(form.is_valid())

    @override_settings(DEBUG=False)
    def test_student_cannot_view_another_student_record(self):
        other = Student.objects.exclude(user__username="student1").first()
        self.client.force_login(User.objects.get(username="student1"))
        for url in [
            reverse("students:detail", args=[other.pk]),
            reverse("examinations:report_card", args=[other.pk]),
            reverse("accounts:child_detail", args=[other.pk]),
            reverse("finance:dashboard"),
            reverse("reports:students") + "?format=csv",
        ]:
            response = self.client.get(url)
            self.assertIn(response.status_code, (302, 403, 404), url)
            self.assertNotContains(
                response, other.full_name, status_code=response.status_code)


class FailClosedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def setUp(self):
        cache.clear()

    def test_user_without_profile_gets_no_admin_dashboard(self):
        orphan = User.objects.create_user(
            username="noprofile", password="Str0ng!Passw0rd")
        self.client.force_login(orphan)
        response = self.client.get(reverse("core:dashboard"))
        self.assertContains(response, "no school role")
        self.assertNotContains(response, "Fees collected")

    def test_parent_without_guardian_cannot_view_orphan_student(self):
        from accounts.models import Profile

        user = User.objects.create_user(
            username="orphanparent", password="Str0ng!Passw0rd")
        Profile.objects.create(user=user, role=Profile.Role.PARENT)
        orphan_student = Student.objects.create(
            first_name="Orphan", last_name="Child",
            school_class=SchoolClass.objects.get(name="JHS 1", stream="A"),
            parent=None)
        self.client.force_login(user)
        response = self.client.get(
            reverse("accounts:child_detail", args=[orphan_student.pk]))
        self.assertNotContains(
            response, "Orphan Child", status_code=response.status_code)

    def test_print_buttons_use_data_attribute_not_inline_script(self):
        self.client.force_login(User.objects.get(username="admin"))
        from finance.models import Payment

        payment = Payment.objects.first()
        response = self.client.get(
            reverse("finance:receipt", args=[payment.pk]))
        self.assertContains(response, "data-print")
        self.assertNotContains(response, "onclick")

    def test_promotion_rejects_malformed_and_lower_target(self):
        self.client.force_login(User.objects.get(username="admin"))
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        basic_1 = SchoolClass.objects.get(name="Basic 1", stream="A")
        for target in ["abc", str(basic_1.pk), str(jhs_1.pk)]:
            response = self.client.post(
                reverse("academics:class_promote", args=[jhs_1.pk]),
                {"target_class": target})
            self.assertEqual(response.status_code, 302)
        self.assertEqual(
            jhs_1.students.filter(is_active=True).count(), 3)
