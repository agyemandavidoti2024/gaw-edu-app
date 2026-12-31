"""Teacher platform audit + "new student added" notification tests.

Oti had not logged in as a teacher yet, so this file walks the whole
teacher side with the seeded teacher1 account: dashboard, my
classes/subjects, students, attendance, marks, timetable and
announcements -- and checks teachers stay out of admin-only areas.
It also proves a public application announces "New student added"
to administrators and to the class teacher.
"""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from academics.models import SchoolClass
from attendance.models import AttendanceRecord
from communications.models import Notification
from examinations.models import Examination, Result
from students.models import Student


class NewStudentNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)

    def _apply_jhs_1(self):
        self.client.logout()
        return self.client.post(reverse("core:admissions"), {
            "student_first_name": "Fresh", "student_last_name": "Arrival",
            "preferred_class": "JHS 1",
            "full_name": "Arrival Guardian",
            "guardian_relationship": "Father",
            "email": "guardian@example.com", "phone": "0244999888",
            "message": "Applying for JHS 1, please.",
            "website_url": "",
        })

    def test_application_notifies_admins_and_class_teacher(self):
        jhs_1 = SchoolClass.objects.get(name="JHS 1", stream="A")
        class_teacher_user = jhs_1.class_teacher.user
        response = self._apply_jhs_1()
        self.assertEqual(response.status_code, 200)
        student = Student.objects.get(
            first_name="Fresh", last_name="Arrival")
        title = "New student added: Fresh Arrival (JHS 1A)"
        for username in ("admin", "schooladmin"):
            user = User.objects.get(username=username)
            self.assertTrue(Notification.objects.filter(
                user=user, title=title, is_read=False).exists(), username)
        self.assertTrue(Notification.objects.filter(
            user=class_teacher_user, title=title).exists())
        # The new student is not notified about themselves.
        self.assertFalse(Notification.objects.filter(
            user=student.user, title=title).exists())

        # Admin dashboard: banner at the top, linking to the record.
        self.client.force_login(User.objects.get(username="schooladmin"))
        dashboard = self.client.get(reverse("core:dashboard"))
        self.assertContains(dashboard, title)
        self.assertContains(
            dashboard,
            reverse("students:detail", args=[student.pk]))
        html = dashboard.content.decode()
        self.assertLess(html.index(title), html.index("Total students"))

        # Class teacher dashboard: same banner for their class.
        self.client.force_login(class_teacher_user)
        teacher_dash = self.client.get(reverse("core:dashboard"))
        self.assertContains(teacher_dash, title)
        # And the student is on the class roster with a New badge.
        roster = self.client.get(
            reverse("academics:class_detail", args=[jhs_1.pk]))
        self.assertContains(roster, "Students in JHS 1A (4)")
        self.assertContains(roster, "Fresh Arrival")
        self.assertContains(roster, '<span class="pill late">New</span>')


class TeacherPlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)
        cls.teacher_user = User.objects.get(username="teacher1")
        cls.teacher = cls.teacher_user.teacher_record

    def setUp(self):
        self.client.force_login(self.teacher_user)

    def _my_class_ids(self):
        ids = set(self.teacher.teaching_assignments.values_list(
            "school_class_id", flat=True))
        ids.update(self.teacher.classes_in_charge.values_list(
            "id", flat=True))
        return ids

    def test_dashboard_shows_my_classes_subjects_and_students(self):
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Teacher dashboard")
        self.assertContains(response, "My classes &amp; subjects")
        self.assertContains(response, "Students in my classes")
        assignment = self.teacher.teaching_assignments.first()
        self.assertIsNotNone(assignment)
        self.assertContains(response, str(assignment.school_class))
        self.assertContains(response, assignment.subject.name)
        # No admin-only shortcuts on the teacher dashboard.
        self.assertNotContains(response, "Add new student")
        self.assertNotContains(response, "Record payment")

    def test_students_list_only_my_classes_three_each(self):
        response = self.client.get(reverse("students:list"))
        self.assertEqual(response.status_code, 200)
        expected = Student.objects.filter(
            school_class_id__in=self._my_class_ids(),
            is_active=True).count()
        self.assertContains(response, f"{expected} students shown")
        # A student in a class teacher1 neither teaches nor leads
        # must not be listed or openable.
        outsider = Student.objects.exclude(
            school_class_id__in=self._my_class_ids()).first()
        self.assertIsNotNone(outsider)
        self.assertNotContains(response, outsider.full_name)
        detail = self.client.get(
            reverse("students:detail", args=[outsider.pk]))
        self.assertEqual(detail.status_code, 404)

    def test_student_detail_hides_fees_from_teacher(self):
        mine = Student.objects.filter(
            school_class_id__in=self._my_class_ids()).first()
        response = self.client.get(
            reverse("students:detail", args=[mine.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, mine.full_name)
        self.assertNotContains(response, "Fees charged")
        self.assertNotContains(response, "Record payment")

    def test_mark_attendance_for_my_class(self):
        school_class = SchoolClass.objects.filter(
            id__in=self._my_class_ids()).order_by("level").first()
        students = list(school_class.students.filter(is_active=True))
        self.assertEqual(len(students), 3)
        page = self.client.get(
            reverse("attendance:mark") + f"?class={school_class.pk}")
        self.assertContains(page, students[0].full_name)
        data = {"school_class": school_class.pk, "date": "2026-01-05"}
        for student in students:
            data[f"status_{student.id}"] = "PRESENT"
        data[f"status_{students[0].id}"] = "LATE"
        response = self.client.post(
            reverse("attendance:mark"), data, follow=True)
        self.assertContains(response, "Attendance saved for 3 student(s)")
        self.assertEqual(AttendanceRecord.objects.filter(
            school_class=school_class, date="2026-01-05").count(), 3)
        listing = self.client.get(reverse("attendance:list"))
        self.assertContains(listing, students[0].full_name)

    def test_enter_marks_for_my_assignment(self):
        assignment = self.teacher.teaching_assignments.first()
        examination = Examination.objects.first()
        self.assertIsNotNone(examination)
        students = list(assignment.school_class.students.filter(
            is_active=True))
        page = self.client.get(
            reverse("examinations:enter_marks")
            + f"?examination={examination.pk}&assignment={assignment.pk}")
        self.assertContains(page, students[0].full_name)
        data = {"examination": examination.pk,
                "assignment": assignment.pk}
        for student in students:
            data[f"mark_{student.id}"] = "80"
        response = self.client.post(
            reverse("examinations:enter_marks"), data, follow=True)
        self.assertContains(response, "Saved marks for 3 student(s)")
        self.assertEqual(Result.objects.filter(
            examination=examination, subject=assignment.subject,
            student__in=students).count(), 3)
        results = self.client.get(reverse("examinations:results"))
        self.assertContains(results, students[0].full_name)

    def test_timetable_and_announcements_load(self):
        mine = self.client.get(reverse("timetable:view") + "?mine=1")
        self.assertEqual(mine.status_code, 200)
        self.assertContains(mine, "Timetable")
        announcements = self.client.get(
            reverse("communications:announcements"))
        self.assertEqual(announcements.status_code, 200)
        notifications = self.client.get(
            reverse("communications:notifications"))
        self.assertEqual(notifications.status_code, 200)

    def test_class_pages_hide_admin_controls_from_teacher(self):
        school_class = SchoolClass.objects.filter(
            id__in=self._my_class_ids()).order_by("level").first()
        roster = self.client.get(
            reverse("academics:class_detail", args=[school_class.pk]))
        self.assertContains(roster, "Students in")
        self.assertNotContains(roster, "Edit class")
        self.assertNotContains(roster, "Register student in")
        self.assertNotContains(roster, "Promote students")
        classes = self.client.get(reverse("academics:class_list"))
        self.assertNotContains(classes, "+ Create class")
        subjects = self.client.get(reverse("academics:subject_list"))
        self.assertNotContains(subjects, "+ Create subject")
        reports = self.client.get(reverse("reports:index"))
        self.assertNotContains(reports, "Fee payments")
        self.assertNotContains(reports, "Outstanding balances")
        self.assertContains(reports, "Attendance")

    def test_teacher_blocked_from_admin_only_areas(self):
        blocked = [
            reverse("students:create"),
            reverse("core:enquiry_list"),
            reverse("finance:dashboard"),
            reverse("finance:payment_create"),
            reverse("core:school_settings"),
            reverse("academics:class_create"),
            reverse("examinations:grade_rules"),
            reverse("reports:finance"),
            reverse("accounts:parent_list"),
        ]
        for url in blocked:
            response = self.client.get(url)
            # role_required redirects back to the dashboard.
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse("core:dashboard"),
                          response["Location"], url)

    def test_teacher_cannot_confirm_application(self):
        from core.models import PublicEnquiry
        self.client.logout()
        self.client.post(reverse("core:admissions"), {
            "student_first_name": "Guard", "student_last_name": "Test",
            "preferred_class": "Basic 1",
            "full_name": "Guard Guardian",
            "guardian_relationship": "Mother",
            "email": "", "phone": "0244777666",
            "message": "Applying.", "website_url": "",
        })
        enquiry = PublicEnquiry.objects.get(student_first_name="Guard")
        self.client.force_login(self.teacher_user)
        response = self.client.post(
            reverse("core:enquiry_confirm", args=[enquiry.pk]))
        self.assertEqual(response.status_code, 302)
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.NEW)
