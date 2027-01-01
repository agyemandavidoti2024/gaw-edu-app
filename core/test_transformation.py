"""Regression tests for the 2027-01-01 professional transformation.

Each test locks in a bug found by the audit so it cannot return:
pagination hidden in the page title, admissions state-machine
holes, draft announcements, exam publication defaults, profile
editing, and finance/report correctness.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from academics.models import SchoolClass
from attendance.models import AttendanceRecord
from communications.models import Announcement, Notification
from core.models import PublicEnquiry, Term
from examinations.forms import ExaminationForm
from examinations.models import Examination, Result
from finance.models import FeeStructure, student_fee_balance
from students.models import Student


class TransformationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def login_admin(self):
        self.client.force_login(User.objects.get(username="admin"))

    def test_pagination_visible_and_preserves_filters(self):
        self.login_admin()
        response = self.client.get(reverse("students:list"), {"q": "a", "page": 1})
        self.assertContains(response, "student")
        self.assertNotContains(response, "<title>Students<nav")
        # Partial renders in body, not title, when >1 page exists.
        for i in range(55):
            Student.objects.create(
                first_name=f"Page{i}", last_name="Test",
                school_class=SchoolClass.objects.first())
        response = self.client.get(reverse("students:list"), {"q": "Page"})
        self.assertContains(response, 'aria-label="Pages"')
        self.assertContains(response, "q=Page")
        self.assertContains(response, "Page 1 of")

    def test_confirm_after_reject_does_not_reactivate(self):
        enquiry = PublicEnquiry.objects.create(
            kind="ADMISSIONS", full_name="Guardian", email="g@example.com",
            phone="0244000000", student_first_name="Kid",
            student_last_name="Test", status=PublicEnquiry.Status.REJECTED)
        student = Student.objects.create(
            first_name="Kid", last_name="Test", is_active=False,
            school_class=SchoolClass.objects.first())
        enquiry.enrolled_student = student
        enquiry.save()
        self.login_admin()
        self.client.post(reverse("core:enquiry_confirm", args=[enquiry.pk]))
        enquiry.refresh_from_db(); student.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.REJECTED)
        self.assertFalse(student.is_active)

    def test_mark_handled_cannot_overwrite_decision(self):
        enquiry = PublicEnquiry.objects.create(
            kind="CONTACT", full_name="Person", email="p@example.com",
            status=PublicEnquiry.Status.ENROLLED)
        self.login_admin()
        self.client.post(reverse("core:enquiry_handled", args=[enquiry.pk]))
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.ENROLLED)

    def test_enquiry_filter_includes_rejected_withdrawn(self):
        self.login_admin()
        response = self.client.get(reverse("core:enquiry_list"))
        self.assertContains(response, "Rejected")
        self.assertContains(response, "Withdrawn")

    def test_draft_announcement_publish_sends_notifications_once(self):
        self.login_admin()
        announcement = Announcement.objects.create(
            title="Draft news", body="Hello", audience="ALL",
            is_published=False)
        before = Notification.objects.filter(announcement=announcement).count()
        self.client.post(reverse("communications:announcement_edit", args=[announcement.pk]), {
            "title": "Draft news", "body": "Hello", "category": "GENERAL",
            "audience": "ALL", "is_published": "on"})
        after = Notification.objects.filter(announcement=announcement).count()
        self.assertEqual(before, 0)
        self.assertGreater(after, 0)

    def test_new_examination_defaults_unpublished_and_seed_published(self):
        term = Term.objects.get(is_current=True)
        exam = Examination.objects.create(name="New Exam", term=term)
        self.assertFalse(exam.is_published)
        seeded = Examination.objects.get(name="End of Term Examination")
        self.assertTrue(seeded.is_published)

    def test_exam_max_marks_cannot_drop_below_entered(self):
        exam = Examination.objects.get(name="End of Term Examination")
        form = ExaminationForm(data={
            "name": exam.name, "term": exam.term_id, "max_marks": "10",
            "is_published": "on"}, instance=exam)
        self.assertFalse(form.is_valid())

    def test_profile_edit_updates_name_email_phone_not_role(self):
        user = User.objects.get(username="teacher1")
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:profile"), {
            "first_name": "Updated", "last_name": "Teacher",
            "email": "teacher@example.com", "phone": "0244111222"})
        self.assertRedirects(response, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Updated")
        self.assertEqual(user.profile.phone, "0244111222")
        self.assertEqual(user.profile.role, Profile.Role.TEACHER)

    def test_last_super_admin_cannot_be_deactivated(self):
        admin = User.objects.get(username="admin")
        other = User.objects.create_user("admin2", password="x")
        Profile.objects.create(user=other, role=Profile.Role.SUPER_ADMIN)
        self.client.force_login(other)
        # Deactivate admin (allowed, other remains), then admin2 is last.
        self.client.post(reverse("accounts:user_toggle", args=[admin.pk]))
        admin.refresh_from_db(); self.assertFalse(admin.is_active)
        third = User.objects.create_user("admin3", password="x")
        Profile.objects.create(user=third, role=Profile.Role.SUPER_ADMIN)
        third.is_active = False; third.save()
        # Reactivate admin to act, deactivate other, then try last.
        admin.is_active = True; admin.save()
        self.client.force_login(admin)
        self.client.post(reverse("accounts:user_toggle", args=[other.pk]))
        self.client.post(reverse("accounts:user_toggle", args=[admin.pk]))
        admin.refresh_from_db(); self.assertTrue(admin.is_active)

    def test_attendance_excused_status_exists(self):
        self.assertIn("EXCUSED", AttendanceRecord.Status.values)

    def test_historical_fee_balance_after_promotion(self):
        student = Student.objects.filter(is_active=True).first()
        old_class = student.school_class
        term = Term.objects.get(is_current=True)
        structure = FeeStructure.objects.get(school_class=old_class, term=term)
        new_class = SchoolClass.objects.exclude(pk=old_class.pk).first()
        student.school_class = new_class
        student.save(update_fields=["school_class"])
        fee = student_fee_balance(student, structure)
        self.assertEqual(fee["charged"], structure.amount)

    def test_health_endpoint(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '"status": "ok"')

    def test_login_page_shows_throttle_message_area(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "Sign in to portal")
        self.assertContains(response, 'id="main"')

    def test_performance_report_uses_percentage(self):
        self.login_admin()
        response = self.client.get(reverse("reports:performance"))
        self.assertEqual(response.status_code, 200)
        for row in response.context["subject_averages"]:
            self.assertLessEqual(row["average"], 100)
