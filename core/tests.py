"""Automated tests: auth, roles, isolation, and core workflows."""
import datetime
import re
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSubject, SchoolClass, Subject
from accounts.models import ParentGuardian, Profile
from attendance.models import AttendanceRecord
from communications.models import Announcement, Notification
from examinations.models import Examination, Result, grade_for_percentage
from finance.models import FeeStructure, Payment, student_fee_balance
from students.models import Student
from teachers.models import Teacher
from timetable.models import TimetableEntry

from .models import AcademicYear, Term


def make_user(username, role, password="TestPass@123", superuser=False):
    user = User.objects.create_user(
        username=username, password=password,
        first_name=username.title(), last_name="Tester",
    )
    if superuser:
        user.is_superuser = True
        user.is_staff = True
        user.save()
    Profile.objects.create(user=user, role=role)
    return user


class SchoolSystemTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin", Profile.Role.SUPER_ADMIN, superuser=True)
        cls.year = AcademicYear.objects.create(
            name="2025/2026", start_date=datetime.date(2025, 9, 1),
            end_date=datetime.date(2026, 7, 31), is_current=True)
        cls.term = Term.objects.create(
            academic_year=cls.year, name="Term 1",
            start_date=datetime.date(2025, 9, 1),
            end_date=datetime.date(2025, 12, 19), is_current=True)
        cls.maths = Subject.objects.create(name="Mathematics", code="MATH")
        cls.english = Subject.objects.create(name="English", code="ENG")

        cls.teacher_user = make_user("teacher1", Profile.Role.TEACHER)
        cls.teacher = Teacher.objects.create(
            user=cls.teacher_user, first_name="Ama", last_name="Serwaa")
        cls.other_teacher_user = make_user("teacher2", Profile.Role.TEACHER)
        cls.other_teacher = Teacher.objects.create(
            user=cls.other_teacher_user, first_name="Kwame", last_name="Mensah")

        cls.class_a = SchoolClass.objects.create(
            name="JHS 1", stream="A", stage=SchoolClass.Stage.JUNIOR_HIGH,
            level=7, class_teacher=cls.teacher)
        cls.class_b = SchoolClass.objects.create(
            name="JHS 1", stream="B", stage=SchoolClass.Stage.JUNIOR_HIGH, level=7)
        cls.assignment = ClassSubject.objects.create(
            school_class=cls.class_a, subject=cls.maths, teacher=cls.teacher)
        ClassSubject.objects.create(
            school_class=cls.class_b, subject=cls.english,
            teacher=cls.other_teacher)

        cls.parent_user = make_user("parent1", Profile.Role.PARENT)
        cls.parent = ParentGuardian.objects.create(
            user=cls.parent_user, first_name="Akosua", last_name="Frimpong",
            phone="0244111111")
        cls.other_parent = ParentGuardian.objects.create(
            first_name="Kojo", last_name="Asante", phone="0244222222")

        cls.student_user = make_user("student1", Profile.Role.STUDENT)
        cls.student = Student.objects.create(
            user=cls.student_user, first_name="Abena", last_name="Frimpong",
            school_class=cls.class_a, parent=cls.parent)
        cls.other_student = Student.objects.create(
            first_name="Kofi", last_name="Asante",
            school_class=cls.class_b, parent=cls.other_parent)

        cls.exam = Examination.objects.create(
            name="End of Term", term=cls.term, max_marks=Decimal("100"))
        cls.fee = FeeStructure.objects.create(
            school_class=cls.class_a, term=cls.term, amount=Decimal("850.00"))


class AuthenticationTests(SchoolSystemTestCase):
    def test_login_page_loads(self):
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 200)

    def test_anonymous_user_redirected_to_login(self):
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/portal/login/", response.url)

    def test_admin_can_log_in_and_see_dashboard(self):
        self.assertTrue(self.client.login(username="admin", password="TestPass@123"))
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total students")

    def test_wrong_password_rejected(self):
        self.assertFalse(self.client.login(username="admin", password="wrong"))

    def test_password_is_hashed(self):
        self.assertNotEqual(self.admin.password, "TestPass@123")
        self.assertTrue(self.admin.password.startswith("pbkdf2_"))

    def test_password_change(self):
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("accounts:password_change"), {
            "old_password": "TestPass@123",
            "new_password1": "NewStrongPass@456",
            "new_password2": "NewStrongPass@456",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.login(
            username="student1", password="NewStrongPass@456"))


class RolePermissionTests(SchoolSystemTestCase):
    def test_student_cannot_open_student_list(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse("students:list"))
        self.assertEqual(response.status_code, 302)

    def test_student_cannot_open_finance(self):
        self.client.force_login(self.student_user)
        self.assertEqual(
            self.client.get(reverse("finance:dashboard")).status_code, 302)

    def test_parent_cannot_open_finance(self):
        self.client.force_login(self.parent_user)
        self.assertEqual(
            self.client.get(reverse("finance:dashboard")).status_code, 302)

    def test_teacher_cannot_create_student(self):
        self.client.force_login(self.teacher_user)
        self.assertEqual(
            self.client.get(reverse("students:create")).status_code, 302)

    def test_teacher_sees_only_assigned_class_students(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse("students:list"))
        self.assertContains(response, "Abena")
        self.assertNotContains(response, "Kofi")

    def test_student_can_view_own_report_card(self):
        self.client.force_login(self.student_user)
        response = self.client.get(
            reverse("examinations:report_card", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)

    def test_student_cannot_view_another_students_report_card(self):
        self.client.force_login(self.student_user)
        response = self.client.get(
            reverse("examinations:report_card", args=[self.other_student.pk]))
        self.assertEqual(response.status_code, 404)

    def test_parent_can_view_linked_child(self):
        self.client.force_login(self.parent_user)
        response = self.client.get(
            reverse("accounts:child_detail", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)

    def test_parent_cannot_view_unlinked_child(self):
        self.client.force_login(self.parent_user)
        response = self.client.get(
            reverse("accounts:child_detail", args=[self.other_student.pk]))
        self.assertEqual(response.status_code, 404)

    def test_parent_cannot_view_unlinked_child_report_card(self):
        self.client.force_login(self.parent_user)
        response = self.client.get(
            reverse("examinations:report_card", args=[self.other_student.pk]))
        self.assertEqual(response.status_code, 404)


class StudentAndTeacherTests(SchoolSystemTestCase):
    def test_student_id_generated(self):
        self.assertTrue(self.student.student_id.startswith("STU-"))
        self.assertTrue(self.student.student_id.endswith(f"{self.student.pk:04d}"))

    def test_teacher_staff_id_generated(self):
        self.assertEqual(self.teacher.staff_id, f"TCH-{self.teacher.pk:04d}")

    def test_admin_registers_student_with_login(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("students:create"), {
            "first_name": "Esi", "last_name": "Darko",
            "school_class": self.class_a.id,
            "guardian_name": "Ama Darko", "guardian_relationship": "Mother",
            "guardian_phone": "0244333333", "guardian_email": "",
            "admission_date": "2025-09-02", "is_active": "on",
            "create_login": "on",
        })
        self.assertEqual(response.status_code, 200)
        student = Student.objects.get(first_name="Esi")
        self.assertTrue(student.student_id)
        self.assertEqual(student.parent.full_name, "Ama Darko")
        self.assertEqual(student.user.profile.role, Profile.Role.STUDENT)
        self.assertEqual(student.user.username, student.student_id.lower())
        self.assertContains(response, student.user.username)

    def test_duplicate_class_subject_assignment_prevented(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClassSubject.objects.create(
                    school_class=self.class_a, subject=self.maths,
                    teacher=self.other_teacher)

    def test_deactivating_student_disables_login(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("students:toggle_active", args=[self.student.pk]))
        self.student.refresh_from_db()
        self.student_user.refresh_from_db()
        self.assertFalse(self.student.is_active)
        self.assertFalse(self.student_user.is_active)


class AttendanceTests(SchoolSystemTestCase):
    def test_duplicate_attendance_prevented_by_constraint(self):
        AttendanceRecord.objects.create(
            student=self.student, school_class=self.class_a,
            date=datetime.date(2025, 10, 1), status="PRESENT")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AttendanceRecord.objects.create(
                    student=self.student, school_class=self.class_a,
                    date=datetime.date(2025, 10, 1), status="ABSENT")

    def test_attendance_class_mismatch_rejected(self):
        record = AttendanceRecord(
            student=self.student, school_class=self.class_b,
            date=datetime.date(2025, 10, 2), status="PRESENT")
        with self.assertRaises(ValidationError):
            record.full_clean()

    def test_teacher_marks_attendance_and_remarking_updates(self):
        self.client.force_login(self.teacher_user)
        url = reverse("attendance:mark")
        data = {"school_class": self.class_a.id, "date": "2025-10-03",
                f"status_{self.student.id}": "ABSENT"}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        data[f"status_{self.student.id}"] = "PRESENT"
        self.client.post(url, data)
        records = AttendanceRecord.objects.filter(
            student=self.student, date=datetime.date(2025, 10, 3))
        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first().status, "PRESENT")


class ExaminationTests(SchoolSystemTestCase):
    def test_grade_bands(self):
        self.assertEqual(grade_for_percentage(85)[0], "A")
        self.assertEqual(grade_for_percentage(72)[0], "B")
        self.assertEqual(grade_for_percentage(45)[0], "E")
        self.assertEqual(grade_for_percentage(20)[0], "F")

    def test_result_percentage_and_grade(self):
        result = Result.objects.create(
            student=self.student, examination=self.exam, subject=self.maths,
            marks_obtained=Decimal("82"))
        self.assertEqual(float(result.percentage), 82.0)
        self.assertEqual(result.grade, "A")

    def test_marks_above_maximum_rejected(self):
        result = Result(
            student=self.student, examination=self.exam, subject=self.maths,
            marks_obtained=Decimal("120"))
        with self.assertRaises(ValidationError):
            result.full_clean()

    def test_duplicate_result_prevented(self):
        Result.objects.create(
            student=self.student, examination=self.exam, subject=self.maths,
            marks_obtained=Decimal("70"))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Result.objects.create(
                    student=self.student, examination=self.exam,
                    subject=self.maths, marks_obtained=Decimal("75"))

    def test_teacher_enters_marks_for_assigned_subject(self):
        self.client.force_login(self.teacher_user)
        response = self.client.post(reverse("examinations:enter_marks"), {
            "examination": self.exam.id,
            "assignment": self.assignment.id,
            f"mark_{self.student.id}": "88",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Result.objects.filter(
            student=self.student, subject=self.maths,
            marks_obtained=Decimal("88")).exists())

    def test_teacher_cannot_enter_marks_for_unassigned_assignment(self):
        other_assignment = ClassSubject.objects.get(
            school_class=self.class_b, subject=self.english)
        self.client.force_login(self.teacher_user)
        self.client.post(reverse("examinations:enter_marks"), {
            "examination": self.exam.id,
            "assignment": other_assignment.id,
            f"mark_{self.other_student.id}": "90",
        })
        self.assertFalse(Result.objects.filter(
            student=self.other_student, subject=self.english).exists())

    def test_report_card_totals(self):
        Result.objects.create(
            student=self.student, examination=self.exam, subject=self.maths,
            marks_obtained=Decimal("80"))
        Result.objects.create(
            student=self.student, examination=self.exam, subject=self.english,
            marks_obtained=Decimal("60"))
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("examinations:report_card", args=[self.student.pk])
            + f"?examination={self.exam.id}")
        self.assertContains(response, "Average:</strong> 70.0%")


class FinanceTests(SchoolSystemTestCase):
    def test_payment_receipt_number_generated(self):
        payment = Payment.objects.create(
            student=self.student, fee_structure=self.fee,
            amount=Decimal("400.00"))
        self.assertTrue(payment.receipt_number.startswith("RCP-"))

    def test_fee_balance_calculation(self):
        Payment.objects.create(
            student=self.student, fee_structure=self.fee,
            amount=Decimal("400.00"))
        Payment.objects.create(
            student=self.student, fee_structure=self.fee,
            amount=Decimal("200.00"))
        balance = student_fee_balance(self.student)
        self.assertEqual(balance["charged"], Decimal("850.00"))
        self.assertEqual(balance["paid"], Decimal("600.00"))
        self.assertEqual(balance["balance"], Decimal("250.00"))

    def test_admin_records_payment(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("finance:payment_create"), {
            "student": self.student.id, "fee_structure": self.fee.id,
            "amount": "850.00", "method": "CASH",
            "payment_date": "2025-10-05",
        })
        payment = Payment.objects.get(student=self.student)
        self.assertRedirects(
            response, reverse("finance:receipt", args=[payment.pk]))

    def _payments_totalling_6700_79(self):
        # Aggregating these on SQLite can yield a float artifact such as
        # 6700.790000000001 if money is handled as float.
        for amount in ("4000.10", "2000.20", "700.49"):
            Payment.objects.create(
                student=self.student, fee_structure=self.fee,
                amount=Decimal(amount))

    def _assert_money_rendered_cleanly(self, response, expected):
        content = response.content.decode()
        self.assertIn(expected, content)
        self.assertIsNone(
            re.search(r"GH₵ [\d,]+\.\d{3,}", content),
            "money rendered with more than 2 decimal places",
        )

    def test_admin_dashboard_money_has_two_decimals(self):
        self._payments_totalling_6700_79()
        self.client.force_login(self.admin)
        response = self.client.get(reverse("core:dashboard"))
        self._assert_money_rendered_cleanly(response, "GH₵ 6,700.79")

    def test_finance_dashboard_and_report_money_has_two_decimals(self):
        self._payments_totalling_6700_79()
        self.client.force_login(self.admin)
        for name in ("finance:dashboard", "reports:finance"):
            response = self.client.get(reverse(name))
            self._assert_money_rendered_cleanly(response, "GH₵ 6,700.79")

    def test_finance_csv_money_is_clean_two_decimal_number(self):
        self._payments_totalling_6700_79()
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("reports:finance") + "?format=csv")
        content = response.content.decode()
        self.assertIn("4000.10", content)
        self.assertIsNone(re.search(r"\d+\.\d{3,}", content))


class TimetableTests(SchoolSystemTestCase):
    def _entry(self, **kwargs):
        defaults = {
            "school_class": self.class_a, "subject": self.maths,
            "teacher": self.teacher, "day": "MON",
            "start_time": datetime.time(8, 0),
            "end_time": datetime.time(9, 0), "room": "Room 7A",
        }
        defaults.update(kwargs)
        return TimetableEntry(**defaults)

    def test_teacher_conflict_prevented(self):
        self._entry().save()
        clash = self._entry(
            school_class=self.class_b, subject=self.english, room="Room 7B",
            start_time=datetime.time(8, 30), end_time=datetime.time(9, 30))
        with self.assertRaises(ValidationError):
            clash.full_clean()

    def test_room_conflict_prevented(self):
        self._entry().save()
        clash = self._entry(
            school_class=self.class_b, subject=self.english,
            teacher=self.other_teacher)
        with self.assertRaises(ValidationError):
            clash.full_clean()

    def test_non_overlapping_entry_allowed(self):
        self._entry().save()
        ok = self._entry(
            subject=self.english, start_time=datetime.time(9, 0),
            end_time=datetime.time(10, 0))
        ok.full_clean()  # should not raise


class CommunicationAndReportTests(SchoolSystemTestCase):
    def test_announcement_creates_notifications_for_audience(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("communications:announcement_create"), {
            "title": "Sports day", "body": "Sports day is on Friday.",
            "audience": "PARENTS", "category": "EVENT", "is_published": "on",
        })
        self.assertTrue(Notification.objects.filter(
            user=self.parent_user, title="Sports day").exists())
        self.assertFalse(Notification.objects.filter(
            user=self.student_user, title="Sports day").exists())

    def test_notification_mark_read_only_own(self):
        announcement = Announcement.objects.create(
            title="Notice", body="Body", audience="ALL")
        notification = Notification.objects.create(
            user=self.parent_user, announcement=announcement, title="Notice")
        self.client.force_login(self.student_user)
        response = self.client.post(
            reverse("communications:mark_read", args=[notification.pk]))
        self.assertEqual(response.status_code, 404)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_student_report_csv(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("reports:students") + "?format=csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(b"Abena Frimpong", response.content)

    def test_relationships(self):
        self.assertEqual(self.student.parent, self.parent)
        self.assertIn(self.student, list(self.parent.children.all()))
        self.assertEqual(self.assignment.teacher, self.teacher)
        self.assertEqual(self.fee.school_class, self.class_a)
