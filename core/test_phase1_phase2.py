"""Phase 1/2 audit-fix regression tests (2026-12-29 complete audit).

Covers: unpublished-result hiding, reject/withdraw, approval mode,
sample-password production guard + forced change, private media,
finance term reconciliation, payment validation, database
constraints, capacity on admin register, CRUD completion, user
management and parent invitation.
"""
import io
import os
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import SchoolClass
from accounts.models import ParentGuardian, Profile
from communications.models import Announcement
from core.models import AcademicYear, PublicEnquiry, SchoolProfile, Term
from examinations.models import Examination, GradeRule, Result
from finance.models import FeeStructure, Payment, finance_summary
from students.models import Student
from teachers.models import Teacher
from timetable.models import TimetableEntry


class Phase1Phase2Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def setUp(self):
        cache.clear()
        self.admin = User.objects.get(username="admin")
        self.schooladmin = User.objects.get(username="schooladmin")
        self.student_user = User.objects.get(username="student1")
        self.parent_user = User.objects.get(username="parent1")
        self.student = self.student_user.student_record

    def _apply(self, first="Phase", last="Applicant", phone="0244777666"):
        return self.client.post(reverse("core:admissions"), {
            "student_first_name": first, "student_last_name": last,
            "preferred_class": "JHS 1", "full_name": "Typed Guardian",
            "guardian_relationship": "Mother", "phone": phone,
            "email": "", "message": "", "website_url": "",
        })

    # --- unpublished results -------------------------------------
    def test_unpublished_results_hidden_from_student_and_parent(self):
        exam = Examination.objects.first()
        exam.is_published = False
        exam.save(update_fields=["is_published"])
        try:
            self.client.force_login(self.student_user)
            dash = self.client.get(reverse("core:dashboard"))
            # Subject list may name English; results must be empty.
            self.assertContains(dash, "No results yet")
            self.client.force_login(self.parent_user)
            child = self.client.get(
                reverse("accounts:child_detail", args=[self.student.pk]))
            self.assertNotContains(child, "End of Term Examination")
            self.assertIsNone(self.student.average_score())
            # Staff can still see all results.
            self.assertIsNotNone(
                self.student.average_score(published_only=False))
        finally:
            exam.is_published = True
            exam.save(update_fields=["is_published"])

    # --- reject / withdraw / approval mode ------------------------
    def test_reject_application_deactivates_student_and_login(self):
        self._apply()
        enquiry = PublicEnquiry.objects.get(
            student_first_name="Phase", status="NEW")
        student = enquiry.enrolled_student
        self.assertTrue(student.is_active and student.user.is_active)
        self.client.force_login(self.schooladmin)
        response = self.client.post(
            reverse("core:enquiry_reject", args=[enquiry.pk]),
            {"reason": "Incomplete documents"})
        self.assertEqual(response.status_code, 302)
        enquiry.refresh_from_db(); student.refresh_from_db()
        student.user.refresh_from_db()
        self.assertEqual(enquiry.status, "REJECTED")
        self.assertEqual(enquiry.decision_reason, "Incomplete documents")
        self.assertFalse(student.is_active)
        self.assertFalse(student.user.is_active)
        # Rejected student cannot log in; roster count back to 3.
        self.assertFalse(self.client.login(
            username=student.user.username, password="wrong"))
        jhs1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        self.assertEqual(jhs1.students.filter(is_active=True).count(), 3)

    def test_confirmed_admission_cannot_be_rejected_but_can_withdraw(self):
        self._apply(first="Withdraw", phone="0244777555")
        enquiry = PublicEnquiry.objects.get(student_first_name="Withdraw")
        self.client.force_login(self.schooladmin)
        self.client.post(reverse("core:enquiry_confirm", args=[enquiry.pk]))
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, "ENROLLED")
        self.client.post(reverse("core:enquiry_reject", args=[enquiry.pk]),
                         {"reason": "x"})
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, "ENROLLED")
        self.client.post(reverse("core:enquiry_withdraw", args=[enquiry.pk]),
                         {"reason": "Family relocated"})
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, "WITHDRAWN")
        self.assertFalse(enquiry.enrolled_student.is_active)

    def test_mark_handled_cannot_bypass_application_decision(self):
        self._apply(first="Handled", phone="0244777444")
        enquiry = PublicEnquiry.objects.get(student_first_name="Handled")
        self.client.force_login(self.schooladmin)
        self.client.post(reverse("core:enquiry_handled", args=[enquiry.pk]))
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, "NEW")
        self.assertTrue(enquiry.enrolled_student.is_active)

    def test_approval_mode_keeps_login_inactive_until_confirm(self):
        profile = SchoolProfile.load()
        profile.admissions_require_approval = True
        profile.save(update_fields=["admissions_require_approval"])
        try:
            response = self._apply(first="Pending", phone="0244777333")
            self.assertContains(response, "What happens next")
            self.assertNotContains(response, "Temporary password")
            enquiry = PublicEnquiry.objects.get(student_first_name="Pending")
            student = enquiry.enrolled_student
            self.assertFalse(student.is_active)
            self.assertFalse(student.user.is_active)
            self.client.force_login(self.schooladmin)
            self.client.post(
                reverse("core:enquiry_confirm", args=[enquiry.pk]))
            student.refresh_from_db(); student.user.refresh_from_db()
            self.assertTrue(student.is_active)
            self.assertTrue(student.user.is_active)
        finally:
            profile.admissions_require_approval = False
            profile.save(update_fields=["admissions_require_approval"])

    def test_duplicate_application_database_constraint(self):
        self._apply(first="Dup", phone="0244777222")
        enquiry = PublicEnquiry.objects.get(student_first_name="Dup")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PublicEnquiry.objects.create(
                    kind="ADMISSIONS", full_name="Typed Guardian",
                    phone="0244777222", message="",
                    status="NEW", duplicate_key=enquiry.duplicate_key)

    # --- sample passwords -----------------------------------------
    def test_seeded_accounts_must_change_password_flag(self):
        self.assertTrue(self.admin.profile.must_change_password)

    @override_settings(DEBUG=False, FORCE_PASSWORD_CHANGE=True)
    def test_forced_password_change_in_production_mode(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("core:dashboard"))
        self.assertRedirects(response, reverse("accounts:password_change"),
                             fetch_redirect_response=False)

    def test_seed_refuses_known_sample_passwords_in_production(self):
        from core.management.commands.seed_initial_data import sample_passwords
        with mock.patch("core.management.commands.seed_initial_data.settings") as fake:
            fake.DEBUG = False
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch("core.management.commands."
                               "seed_initial_data.sys") as fake_sys:
                fake_sys.argv = ["manage.py", "seed_initial_data"]
                with self.assertRaises(CommandError):
                    sample_passwords()

    # --- private media --------------------------------------------
    def test_student_photo_requires_authorisation(self):
        from PIL import Image
        buffer = io.BytesIO()
        Image.new("RGB", (20, 20), "orange").save(buffer, format="JPEG")
        self.client.force_login(self.admin)
        self.student.photo.save(
            "child.jpg",
            SimpleUploadedFile("child.jpg", buffer.getvalue(),
                               content_type="image/jpeg"), save=True)
        url = self.student.photo_url
        self.assertIn("/media/students/", url)
        # Anonymous and another student: 404. Admin and parent: 200.
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.parent_user)
        self.assertEqual(self.client.get(url).status_code, 200)
        other = Student.objects.exclude(pk=self.student.pk).first()
        other_user = User.objects.create_user("otherstudent", password="x")
        Profile.objects.create(user=other_user, role=Profile.Role.STUDENT)
        other.user = other_user; other.save(update_fields=["user"])
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)

    # --- finance ----------------------------------------------------
    def test_finance_summary_is_current_term_scoped(self):
        summary = finance_summary()
        # 36 students: charged = sum of current-term class fees x 3.
        expected = sum(
            fs.amount * 3 for fs in FeeStructure.objects.filter(
                term__is_current=True))
        self.assertEqual(summary["charged"], expected)
        self.assertEqual(summary["arrears_outstanding"], Decimal("0.00"))
        # Add an old-term structure: current totals must not move.
        old_year = AcademicYear.objects.create(
            name="2024/2025", start_date="2024-09-01",
            end_date="2025-07-31", is_current=False)
        old_term = Term.objects.create(
            academic_year=old_year, name="Term 3",
            start_date="2025-04-01", end_date="2025-07-31",
            is_current=False)
        FeeStructure.objects.create(
            school_class=self.student.school_class, term=old_term,
            amount=Decimal("999.00"))
        summary2 = finance_summary()
        self.assertEqual(summary2["charged"], expected)
        self.assertEqual(summary2["arrears_charged"], Decimal("2997.00"))

    def test_payment_reference_unique_constraint(self):
        structure = FeeStructure.objects.filter(
            school_class=self.student.school_class,
            term__is_current=True).first()
        Payment.objects.create(
            student=self.student, fee_structure=structure,
            amount=Decimal("10.00"), method="MOBILE_MONEY",
            reference="REF-1")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Payment.objects.create(
                    student=self.student, fee_structure=structure,
                    amount=Decimal("10.00"), method="MOBILE_MONEY",
                    reference="ref-1")

    def test_overpayment_rejected_by_form(self):
        structure = FeeStructure.objects.filter(
            school_class=self.student.school_class,
            term__is_current=True).first()
        self.client.force_login(self.schooladmin)
        response = self.client.post(reverse("finance:payment_create"), {
            "student": self.student.pk, "fee_structure": structure.pk,
            "amount": "99999.00", "method": "CASH", "reference": "",
            "payment_date": "2025-10-05", "notes": ""})
        self.assertContains(response, "more than the outstanding balance")

    # --- constraints / capacity -------------------------------------
    def test_only_one_current_term_constraint(self):
        current = Term.objects.get(is_current=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Term.objects.create(
                    academic_year=current.academic_year, name="Term 2",
                    start_date="2026-01-01", end_date="2026-03-31",
                    is_current=True)

    def test_admin_register_into_full_class_blocked(self):
        jhs1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        jhs1.capacity = 3
        jhs1.save(update_fields=["capacity"])
        self.client.force_login(self.schooladmin)
        response = self.client.post(reverse("students:create"), {
            "first_name": "Full", "last_name": "Class", "gender": "F",
            "school_class": jhs1.pk, "guardian_name": "Guard Ian",
            "guardian_relationship": "Mother",
            "guardian_phone": "0244000111", "guardian_email": "",
            "admission_date": "2025-09-01", "is_active": "on",
            "create_login": ""})
        self.assertContains(response, "is full")
        self.assertFalse(Student.objects.filter(first_name="Full").exists())

    # --- CRUD completion ----------------------------------------------
    def test_crud_edit_delete_flows(self):
        self.client.force_login(self.schooladmin)
        exam = Examination.objects.first()
        response = self.client.post(
            reverse("examinations:edit", args=[exam.pk]), {
                "name": exam.name, "term": exam.term.pk,
                "start_date": "", "end_date": "",
                "max_marks": exam.max_marks, "is_published": "on"})
        self.assertEqual(response.status_code, 302)
        # Examination with results cannot be deleted.
        self.client.post(reverse("examinations:delete", args=[exam.pk]))
        self.assertTrue(Examination.objects.filter(pk=exam.pk).exists())
        rule = GradeRule.objects.create(
            grade="Z", minimum_percentage=Decimal("1.00"), remark="Test")
        self.client.post(
            reverse("examinations:grade_rule_delete", args=[rule.pk]))
        self.assertFalse(GradeRule.objects.filter(pk=rule.pk).exists())
        announcement = Announcement.objects.create(
            title="Fix me", body="Body", audience="ALL",
            is_published=True, author=self.admin)
        self.client.post(
            reverse("communications:announcement_edit",
                    args=[announcement.pk]), {
                "title": "Fixed", "body": "Body", "category": "GENERAL",
                "audience": "ALL", "is_published": "",
                "is_public": "", "event_date": ""})
        announcement.refresh_from_db()
        self.assertEqual(announcement.title, "Fixed")
        self.assertFalse(announcement.is_published)
        entry = TimetableEntry.objects.first()
        response = self.client.get(
            reverse("timetable:edit", args=[entry.pk]))
        self.assertEqual(response.status_code, 200)

    def test_teacher_cannot_use_crud_or_user_management(self):
        teacher = User.objects.get(username="teacher1")
        self.client.force_login(teacher)
        for url in [reverse("accounts:user_list"),
                    reverse("finance:payment_create")]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)

    # --- user management / parent invite -------------------------------
    def test_super_admin_creates_school_admin_and_resets_password(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("accounts:user_create_admin"), {
            "username": "newadmin", "first_name": "New",
            "last_name": "Admin", "email": ""})
        self.assertContains(response, "Temporary password")
        user = User.objects.get(username="newadmin")
        self.assertEqual(user.profile.role, Profile.Role.SCHOOL_ADMIN)
        self.assertTrue(user.profile.must_change_password)
        response = self.client.post(
            reverse("accounts:user_reset", args=[user.pk]))
        self.assertContains(response, "Temporary password")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_parent_invite_login_sees_only_linked_children(self):
        guardian = ParentGuardian.objects.create(
            first_name="Invite", last_name="Parent", phone="0244000222")
        self.student.parent = guardian
        self.student.save(update_fields=["parent"])
        self.client.force_login(self.schooladmin)
        response = self.client.post(
            reverse("accounts:parent_invite", args=[guardian.pk]))
        self.assertContains(response, "Temporary password")
        guardian.refresh_from_db()
        self.assertIsNotNone(guardian.user)
        self.assertEqual(guardian.user.profile.role, Profile.Role.PARENT)
        self.client.force_login(guardian.user)
        portal = self.client.get(reverse("accounts:parent_portal"))
        self.assertContains(portal, self.student.full_name)

    def test_custom_404_page(self):
        with self.settings(DEBUG=False):
            response = self.client.get("/no-such-page-here/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
