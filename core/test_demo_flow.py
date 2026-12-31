"""Lecturer-demo flow tests: seed rosters, enrolment, student login.

Presentation story: exactly three sample students per class. A Group
Two member applies on the public Admissions page with their own name
(typing their parent/guardian's name), immediately logs in as the
new student with the credentials shown once, then an administrator
logs in, sees them at the top of the dashboard and confirms.
"""
import re

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from academics.models import Enrollment, SchoolClass
from accounts.models import ParentGuardian, Profile
from students.models import Student

from .models import AuditLog, PublicEnquiry


def extract_credentials(html):
    username = re.search(r"Username:</strong> <code>([^<]+)</code>", html)
    password = re.search(
        r"Temporary password:</strong> <code>([^<]+)</code>", html)
    assert username and password, "credentials not shown on page"
    return username.group(1), password.group(1)


class SeedRosterTests(TestCase):
    """Fresh seed: exactly three students per class, 36 total."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def test_exactly_three_students_per_class_and_36_total(self):
        classes = SchoolClass.objects.filter(stream="A").order_by("level")
        self.assertEqual(classes.count(), 12)
        self.assertEqual(Student.objects.count(), 36)
        for school_class in classes:
            self.assertEqual(
                school_class.students.filter(is_active=True).count(), 3,
                str(school_class))

    def test_basic_6_and_jhs_1_rosters_have_the_right_names_only(self):
        basic_6 = SchoolClass.objects.get(name="Basic 6", stream="A")
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        self.assertEqual(
            sorted(s.full_name for s in basic_6.students.all()),
            ["Adjoa Darko", "Efua Owusu", "Kwame Addo"])
        self.assertEqual(
            sorted(s.full_name for s in jhs_1.students.all()),
            ["Abena Frimpong", "Akosua Gyasi", "Kofi Asante"])
        # Abena is the student1 login, linked to parent1's guardian.
        abena = Student.objects.get(first_name="Abena", last_name="Frimpong")
        self.assertEqual(abena.user.username, "student1")
        self.assertEqual(abena.parent.user.username, "parent1")
        # Enrollment records agree with each student's class.
        for student in Student.objects.select_related("school_class"):
            enrollment = Enrollment.objects.get(
                student=student, is_active=True)
            self.assertEqual(enrollment.school_class, student.school_class)

    def test_student_list_runs_in_class_order(self):
        self.client.force_login(User.objects.get(username="admin"))
        response = self.client.get(reverse("students:list"))
        html = response.content.decode()
        self.assertLess(html.index("Efua Owusu"), html.index("Abena Frimpong"))
        self.assertContains(response, "36 students shown")

    def test_reseed_does_not_duplicate_move_or_delete(self):
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        extra = Student.objects.create(
            first_name="Demo", last_name="Learner", school_class=jhs_1)
        abena = Student.objects.get(first_name="Abena", last_name="Frimpong")
        call_command("seed_initial_data", verbosity=0)
        call_command("seed_initial_data", verbosity=0)
        self.assertEqual(Student.objects.count(), 37)
        self.assertTrue(Student.objects.filter(pk=extra.pk).exists())
        abena.refresh_from_db()
        self.assertEqual(str(abena.school_class), "JHS 1A")


class AddStudentDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def _register(self, username, first, last, school_class, create_login=False):
        self.client.force_login(User.objects.get(username=username))
        data = {
            "first_name": first, "last_name": last,
            "date_of_birth": "2013-05-04", "gender": "F",
            "email": "", "phone": "", "address": "",
            "school_class": school_class.pk,
            "guardian_name": "Typed Guardian",
            "guardian_relationship": "Mother",
            "guardian_phone": "0244555555", "guardian_email": "",
            "admission_date": "2025-09-02", "is_active": "on",
        }
        if create_login:
            data["create_login"] = "on"
        return self.client.post(reverse("students:create"), data, follow=True)

    def test_admin_adds_student_and_sees_them_everywhere(self):
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        response = self._register("admin", "New", "Learner", jhs_1)
        student = Student.objects.get(first_name="New", last_name="Learner")
        self.assertContains(
            response, f"New Learner registered in JHS 1A as {student.student_id}")
        self.assertContains(response, "Class JHS 1A")
        listing = self.client.get(
            reverse("students:list") + f"?class={jhs_1.pk}")
        self.assertContains(listing, "New Learner")
        self.assertContains(listing, "4 students shown")
        roster = self.client.get(
            reverse("academics:class_detail", args=[jhs_1.pk]))
        self.assertContains(roster, "Students in JHS 1A (4)")
        self.assertContains(roster, "New Learner")
        self.assertNotContains(roster, "Efua Owusu")
        enrollment = Enrollment.objects.get(student=student, is_active=True)
        self.assertEqual(enrollment.school_class, jhs_1)

    def test_school_admin_adds_student_to_basic_6(self):
        basic_6 = SchoolClass.objects.get(name="Basic 6", stream="A")
        response = self._register("schooladmin", "Basic", "Sixer", basic_6)
        self.assertContains(response, "Basic Sixer registered in Basic 6A")
        roster = self.client.get(
            reverse("academics:class_detail", args=[basic_6.pk]))
        self.assertContains(roster, "Students in Basic 6A (4)")
        self.assertNotContains(roster, "Abena Frimpong")

    def test_direct_register_with_login_shows_credentials_once(self):
        jhs_2 = SchoolClass.objects.get(name="JHS 2", stream="A")
        response = self._register(
            "schooladmin", "Direct", "Login", jhs_2, create_login=True)
        self.assertContains(response, "shown only once")
        username, password = extract_credentials(response.content.decode())
        student = Student.objects.get(first_name="Direct", last_name="Login")
        self.assertEqual(username, student.student_id.lower())
        self.assertEqual(student.user.username, username)
        self.assertEqual(student.user.profile.role, Profile.Role.STUDENT)
        self.assertIsNotNone(authenticate(username=username, password=password))
        # The temporary password is never stored in plain text.
        self.assertNotIn(password, student.user.password)
        self.assertFalse(AuditLog.objects.filter(
            details__icontains=password).exists())
        # And the new student can actually sign in to their dashboard.
        self.client.logout()
        login = self.client.post(reverse("accounts:login"), {
            "username": username, "password": password}, follow=True)
        self.assertContains(login, "JHS 2A")
        self.assertContains(login, "My subjects")

    def test_add_student_validation_is_clear(self):
        self.client.force_login(User.objects.get(username="admin"))
        response = self.client.post(reverse("students:create"), {
            "first_name": "Future", "last_name": "Child",
            "date_of_birth": "2999-01-01", "gender": "M",
            "school_class": SchoolClass.objects.get(
                name="JHS 1", stream="A").pk,
            "guardian_name": "Typed Guardian",
            "guardian_relationship": "Father",
            "guardian_phone": "0244555555", "guardian_email": "",
            "admission_date": "2025-09-02", "is_active": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Date of birth cannot be in the future")
        self.assertFalse(Student.objects.filter(first_name="Future").exists())


class AdmissionsEnrolmentTests(TestCase):
    """Oti's presentation order: apply -> student login -> admin confirms."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def _apply(self, follow=False):
        return self.client.post(reverse("core:admissions"), {
            "student_first_name": "Group", "student_last_name": "Member",
            "preferred_class": "JHS 1",
            "full_name": "Demo Parent", "guardian_relationship": "Mother",
            "email": "parent@example.com", "phone": "0244000111",
            "message": "Applying for JHS 1, please.",
            "website_url": "",
        }, follow=follow)

    def test_apply_then_student_login_then_admin_confirms(self):
        # 1. Not logged in: apply with own details, typed guardian name.
        self.client.logout()
        page = self.client.get(reverse("core:admissions"))
        self.assertNotContains(page, 'name="parent"')
        self.assertContains(page, "type the name")
        response = self._apply()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Save these login details now")
        self.assertContains(response, "shown <strong>only once</strong>")
        username, password = extract_credentials(response.content.decode())

        enquiry = PublicEnquiry.objects.get(student_first_name="Group")
        self.assertEqual(enquiry.status, PublicEnquiry.Status.NEW)
        student = enquiry.enrolled_student
        self.assertIsNotNone(student)
        self.assertEqual(student.full_name, "Group Member")
        self.assertEqual(str(student.school_class), "JHS 1A")
        self.assertEqual(student.parent.full_name, "Demo Parent")
        self.assertEqual(student.parent.relationship, "Mother")
        self.assertEqual(student.parent.phone, "0244000111")
        enrollment = Enrollment.objects.get(student=student, is_active=True)
        self.assertEqual(enrollment.school_class, student.school_class)
        self.assertEqual(username, student.student_id.lower())
        self.assertEqual(student.user.profile.role, Profile.Role.STUDENT)
        self.assertIsNotNone(authenticate(username=username, password=password))
        self.assertNotIn(password, student.user.password)
        self.assertFalse(AuditLog.objects.filter(
            details__icontains=password).exists())

        # 2. Immediately log in as the new student (before any admin).
        login = self.client.post(reverse("accounts:login"), {
            "username": username, "password": password}, follow=True)
        self.assertContains(login, "My dashboard")
        self.assertContains(login, "JHS 1A")
        self.assertContains(login, student.student_id)
        self.assertContains(login, "My subjects")
        self.assertContains(login, "English Language")
        self.assertContains(login, "Fees balance")
        self.assertContains(login, "No results yet")
        self.client.logout()

        # 3. Admin logs in: new student at the top, then confirms.
        self.client.force_login(User.objects.get(username="schooladmin"))
        dashboard = self.client.get(reverse("core:dashboard"))
        html = dashboard.content.decode()
        self.assertContains(dashboard, "New applications")
        self.assertLess(html.index("Group Member"),
                        html.index("Total students"))
        self.assertLess(html.index("Group Member"),
                        html.index("Abena Frimpong")
                        if "Abena Frimpong" in html else len(html))
        listing = self.client.get(reverse("students:list"))
        self.assertContains(listing, "Most recent registrations")
        self.assertContains(listing, "Group Member")
        self.assertContains(listing, "New application")
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        roster = self.client.get(
            reverse("academics:class_detail", args=[jhs_1.pk]))
        self.assertContains(roster, "Students in JHS 1A (4)")
        self.assertContains(roster, "Group Member")
        detail = self.client.get(
            reverse("core:enquiry_detail", args=[enquiry.pk]))
        self.assertContains(detail, "New application")
        self.assertContains(detail, "Confirm admission")
        self.assertContains(detail, "Demo Parent")
        student_page = self.client.get(
            reverse("students:detail", args=[student.pk]))
        self.assertContains(student_page, "Demo Parent")
        self.assertContains(student_page, "Mother")

        confirm = self.client.post(
            reverse("core:enquiry_confirm", args=[enquiry.pk]), follow=True)
        self.assertContains(confirm, "Admission confirmed for Group Member")
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.ENROLLED)
        self.assertIsNotNone(enquiry.handled_at)
        # Confirming again is harmless; enrolling again is blocked.
        self.client.post(reverse("core:enquiry_confirm", args=[enquiry.pk]))
        again = self.client.post(
            reverse("core:enquiry_enrol", args=[enquiry.pk]), {}, follow=True)
        self.assertContains(again, "already been enrolled")
        self.assertEqual(Student.objects.filter(first_name="Group").count(), 1)

    def test_duplicate_application_blocked_gracefully(self):
        first = self._apply()
        self.assertContains(first, "Save these login details now")
        self.assertEqual(Student.objects.count(), 37)
        second = self._apply()
        self.assertEqual(second.status_code, 200)
        self.assertContains(second, "already exists")
        self.assertContains(second, "no new account was created")
        self.assertEqual(Student.objects.count(), 37)
        self.assertEqual(
            PublicEnquiry.objects.filter(student_first_name="Group").count(), 1)

    def test_teacher_student_parent_cannot_confirm_or_enrol(self):
        self._apply()
        enquiry = PublicEnquiry.objects.get(student_first_name="Group")
        for username in ("teacher1", "student1", "parent1"):
            self.client.force_login(User.objects.get(username=username))
            for name in ("core:enquiry_confirm", "core:enquiry_enrol"):
                response = self.client.post(
                    reverse(name, args=[enquiry.pk]), {})
                self.assertEqual(response.status_code, 302, (username, name))
            self.client.logout()
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.NEW)

    def test_register_form_has_no_parent_dropdown(self):
        self.client.force_login(User.objects.get(username="admin"))
        page = self.client.get(reverse("students:create"))
        self.assertNotContains(page, 'name="parent"')
        self.assertContains(page, "type the name")
        self.assertNotContains(page, "Akosua Frimpong")
        # Edit form prefills typed guardian and keeps parent1 link.
        abena = Student.objects.get(first_name="Abena", last_name="Frimpong")
        edit = self.client.get(reverse("students:edit", args=[abena.pk]))
        self.assertNotContains(edit, 'name="parent"')
        self.assertContains(edit, "Akosua Frimpong")
        response = self.client.post(
            reverse("students:edit", args=[abena.pk]), {
                "first_name": "Abena", "last_name": "Frimpong",
                "date_of_birth": abena.date_of_birth.isoformat(),
                "gender": "F", "email": "", "phone": "", "address": "",
                "school_class": abena.school_class.pk,
                "guardian_name": "Akosua Frimpong",
                "guardian_relationship": "Mother",
                "guardian_phone": "0244111111",
                "guardian_email": "parent1@example.com",
                "admission_date": abena.admission_date.isoformat(),
                "is_active": "on",
            }, follow=True)
        self.assertContains(response, "Akosua Frimpong")
        abena.refresh_from_db()
        self.assertEqual(abena.parent.user.username, "parent1")
