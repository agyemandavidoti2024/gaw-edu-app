"""Initial sample data and first-login accounts for G.A.W EDU APP.

Usage:  python manage.py seed_initial_data
Safe to run repeatedly: records are fetched or created, never duplicated,
and existing records are not deleted. Running it on an older database adds
the Basic 1 to SHS 3 class structure alongside any classes already there.
Initial passwords are documented in README.md and must be changed before
the system is used with real school records.
"""
import datetime
import os
import sys
from decimal import Decimal

from django.contrib.auth.models import User
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from academics.models import ClassSubject, Enrollment, SchoolClass, Subject
from accounts.models import ParentGuardian, Profile
from attendance.models import AttendanceRecord
from communications.models import Announcement
from core.models import AcademicYear, SchoolProfile, Term
from examinations.models import Examination, GradeRule, Result
from finance.models import FeeStructure, Payment
from students.models import Student
from teachers.models import Teacher
from timetable.models import TimetableEntry

# Known sample passwords are for LOCAL presentation only. In
# production (DEBUG=False) the seed refuses to use them: set
# SAMPLE_ADMIN_PASSWORD, SAMPLE_SCHOOLADMIN_PASSWORD,
# SAMPLE_TEACHER1_PASSWORD, SAMPLE_STUDENT1_PASSWORD and
# SAMPLE_PARENT1_PASSWORD in the environment instead, and every
# seeded account must change its password at first login.
INITIAL_PASSWORDS = {
    "admin": "Admin@12345",
    "schooladmin": "SchoolAdmin@12345",
    "teacher1": "Teacher@12345",
    "student1": "Student@12345",
    "parent1": "Parent@12345",
}


def sample_passwords():
    passwords, missing = {}, []
    for username, known in INITIAL_PASSWORDS.items():
        env_name = f"SAMPLE_{username.upper()}_PASSWORD"
        value = os.environ.get(env_name, "").strip()
        if value:
            passwords[username] = value
        elif settings.DEBUG or "test" in sys.argv or os.environ.get(
                "ALLOW_KNOWN_SAMPLE_PASSWORDS", "").lower() == "true":
            passwords[username] = known
        else:
            missing.append(env_name)
    if missing:
        raise CommandError(
            "Refusing to seed known sample passwords in production. "
            "Set these environment variables first: "
            + ", ".join(missing)
            + " (or set SEED_INITIAL_DATA=false to skip seeding).")
    return passwords

# Subjects taught at each stage. SHS electives are deliberately not seeded
# as a claim: the school adds its real elective subjects in the portal.
SUBJECTS_BY_STAGE = {
    SchoolClass.Stage.LOWER_PRIMARY: ["ENG", "MATH", "OWOP", "RME", "GHL", "CRE", "ICT"],
    SchoolClass.Stage.UPPER_PRIMARY: ["ENG", "MATH", "SCI", "SOC", "RME", "GHL", "CRE", "ICT"],
    SchoolClass.Stage.JUNIOR_HIGH: ["ENG", "MATH", "SCI", "SOC", "RME", "GHL", "CRE", "ICT", "FRE"],
    SchoolClass.Stage.SENIOR_HIGH: ["ENG", "MATH", "SCI", "SOC", "ICT"],
}

SUBJECT_NAMES = [
    ("English Language", "ENG"), ("Mathematics", "MATH"),
    ("Integrated Science", "SCI"), ("Social Studies", "SOC"),
    ("Our World Our People", "OWOP"),
    ("Religious and Moral Education", "RME"),
    ("Ghanaian Language", "GHL"), ("Creative Arts", "CRE"),
    ("Computing", "ICT"), ("French", "FRE"),
]

# One stream per level, Basic 1 (level 1) to SHS 3 (level 12).
CLASS_STRUCTURE = [
    ("Basic 1", 1), ("Basic 2", 2), ("Basic 3", 3),
    ("Basic 4", 4), ("Basic 5", 5), ("Basic 6", 6),
    ("JHS 1", 7), ("JHS 2", 8), ("JHS 3", 9),
    ("SHS 1", 10), ("SHS 2", 11), ("SHS 3", 12),
]

# Sample fee per term by stage (editable in Portal -> Fees & finance).
FEE_BY_STAGE = {
    SchoolClass.Stage.LOWER_PRIMARY: Decimal("600.00"),
    SchoolClass.Stage.UPPER_PRIMARY: Decimal("700.00"),
    SchoolClass.Stage.JUNIOR_HIGH: Decimal("850.00"),
    SchoolClass.Stage.SENIOR_HIGH: Decimal("1200.00"),
}


def make_user(username, password, first, last, role, superuser=False):
    user, created = User.objects.get_or_create(
        username=username,
        defaults={"first_name": first, "last_name": last,
                  "email": f"{username}@example.com"},
    )
    if created:
        user.set_password(password)
        user.is_staff = superuser
        user.is_superuser = superuser
        user.save()
    profile, _ = Profile.objects.update_or_create(
        user=user, defaults={"role": role})
    if created and not profile.must_change_password:
        profile.must_change_password = True
        profile.save(update_fields=["must_change_password", "updated_at"])
    if superuser and not (user.is_staff and user.is_superuser):
        user.is_staff = True
        user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])
    return user


def update_school_profile():
    """Create the profile, upgrading old default branding if untouched."""
    profile = SchoolProfile.load()
    changed = []
    # Only replace values still at the previous defaults, so details the
    # school has already entered are preserved.
    upgrades = {
        "name": ("G.A.W EDU APP", "G.A.W School"),
        "motto": ("", "Learn, Grow, Succeed"),
        "primary_color": ("#123c69", "#3b3230"),
        "accent_color": ("#e9a426", "#f0a13c"),
    }
    for field, (old_value, new_value) in upgrades.items():
        if getattr(profile, field) == old_value:
            setattr(profile, field, new_value)
            changed.append(field)
    if profile.introduction.startswith("Welcome to G.A.W EDU APP"):
        profile.introduction = profile.introduction.replace(
            "Welcome to G.A.W EDU APP", "Welcome to G.A.W School", 1)
        changed.append("introduction")
    if changed:
        profile.save(update_fields=changed + ["updated_at"])
    return profile


class Command(BaseCommand):
    help = "Create idempotent initial sample data and first-login accounts."

    def handle(self, *args, **options):
        passwords = sample_passwords()
        today = timezone.localdate()
        year, _ = AcademicYear.objects.get_or_create(
            name="2025/2026",
            defaults={
                "start_date": datetime.date(2025, 9, 1),
                "end_date": datetime.date(2026, 7, 31),
                "is_current": True,
            },
        )
        term, _ = Term.objects.get_or_create(
            academic_year=year, name="Term 1",
            defaults={
                "start_date": datetime.date(2025, 9, 1),
                "end_date": datetime.date(2025, 12, 19),
                "is_current": True,
            },
        )

        update_school_profile()
        admin = make_user("admin", passwords["admin"], "System", "Administrator",
                          Profile.Role.SUPER_ADMIN, superuser=True)
        make_user("schooladmin", passwords["schooladmin"], "School",
                  "Administrator", Profile.Role.SCHOOL_ADMIN)

        subjects = {}
        for name, code in SUBJECT_NAMES:
            subjects[code], _ = Subject.objects.get_or_create(
                code=code, defaults={"name": name})

        teacher_data = [
            ("teacher1", "Ama", "Serwaa", "B.Ed Mathematics"),
            ("teacher2", "Kwame", "Mensah", "B.A. English"),
            ("teacher3", "Efua", "Boateng", "B.Sc. Biology"),
            ("teacher4", "Yaw", "Owusu", "B.Sc. Computer Science"),
            ("teacher5", "Akua", "Addo", "B.Ed Primary Education"),
            ("teacher6", "Kojo", "Antwi", "B.A. Social Studies"),
            ("teacher7", "Esi", "Quarshie", "B.Ed Creative Arts"),
            ("teacher8", "Nana", "Darko", "B.Sc. Integrated Science"),
        ]
        teachers = []
        for username, first, last, qualification in teacher_data:
            user = make_user(username, passwords["teacher1"], first, last,
                             Profile.Role.TEACHER)
            teacher, _ = Teacher.objects.get_or_create(
                user=user,
                defaults={
                    "first_name": first, "last_name": last,
                    "email": f"{username}@example.com",
                    "phone": "0244000000", "qualification": qualification,
                    "date_joined": datetime.date(2022, 9, 1),
                },
            )
            teachers.append(teacher)

        # Classes: Basic 1A to SHS 3A, grouped by stage.
        classes = {}
        for index, (name, level) in enumerate(CLASS_STRUCTURE):
            stage = SchoolClass.stage_for_level(level)
            school_class, _ = SchoolClass.objects.get_or_create(
                name=name, stream="A",
                defaults={
                    "stage": stage, "level": level, "capacity": 40,
                    "room": f"{name} classroom",
                    "class_teacher": teachers[index % len(teachers)],
                },
            )
            if school_class.stage != stage or school_class.level != level:
                school_class.stage = stage
                school_class.level = level
                school_class.save(update_fields=["stage", "level"])
            classes[f"{name}A"] = school_class

        # Assign each stage's subjects, rotating teachers.
        for class_index, (name, level) in enumerate(CLASS_STRUCTURE):
            school_class = classes[f"{name}A"]
            for subject_index, code in enumerate(
                    SUBJECTS_BY_STAGE[school_class.stage]):
                teacher = teachers[(class_index + subject_index) % len(teachers)]
                ClassSubject.objects.get_or_create(
                    school_class=school_class, subject=subjects[code],
                    defaults={"teacher": teacher, "periods_per_week": 4},
                )

        parent_user = make_user("parent1", passwords["parent1"],
                                "Akosua", "Frimpong", Profile.Role.PARENT)
        parent, _ = ParentGuardian.objects.get_or_create(
            user=parent_user,
            defaults={"first_name": "Akosua", "last_name": "Frimpong",
                      "relationship": "Mother",
                      "email": "parent1@example.com", "phone": "0244111111",
                      "occupation": "Trader"},
        )
        other_parent, _ = ParentGuardian.objects.get_or_create(
            first_name="Kojo", last_name="Asante",
            defaults={"relationship": "Father", "phone": "0244222222",
                      "email": "kojo.asante@example.com"},
        )

        # Exactly THREE sample students per class (36 total across
        # Basic 1 to SHS 3): enough for the system to look real, not
        # a crowd. During presentation, Group Two members apply with
        # their own details, an administrator enrols them, and each
        # member logs in and sees their name in the records/roster.
        # The first two names per class are unchanged from the earlier
        # seed, so re-running this on an existing database simply adds
        # the third student per class without moving or deleting any
        # existing record. JHS 1 is the level after Basic 6; there is
        # no "Basic 7" class.
        student_names = [
            ("Esi", "Darko", "Basic 1A", other_parent, "F"),
            ("Nana", "Osei", "Basic 1A", other_parent, "M"),
            ("Ama", "Boateng", "Basic 1A", other_parent, "F"),
            ("Adjoa", "Appiah", "Basic 2A", other_parent, "F"),
            ("Kwabena", "Antwi", "Basic 2A", other_parent, "M"),
            ("Kojo", "Mensah", "Basic 2A", other_parent, "M"),
            ("Maame", "Gyasi", "Basic 3A", other_parent, "F"),
            ("Fiifi", "Arthur", "Basic 3A", other_parent, "M"),
            ("Akua", "Owusu", "Basic 3A", other_parent, "F"),
            ("Araba", "Quarshie", "Basic 4A", other_parent, "F"),
            ("Paa", "Nyarko", "Basic 4A", other_parent, "M"),
            ("Yaw", "Asante", "Basic 4A", other_parent, "M"),
            ("Akosua", "Boateng", "Basic 5A", other_parent, "F"),
            ("Yaw", "Mensah", "Basic 5A", other_parent, "M"),
            ("Efua", "Antwi", "Basic 5A", other_parent, "F"),
            ("Efua", "Owusu", "Basic 6A", other_parent, "F"),
            ("Kwame", "Addo", "Basic 6A", other_parent, "M"),
            ("Adjoa", "Darko", "Basic 6A", other_parent, "F"),
            ("Abena", "Frimpong", "JHS 1A", parent, "F"),
            ("Kofi", "Asante", "JHS 1A", other_parent, "M"),
            ("Akosua", "Gyasi", "JHS 1A", other_parent, "F"),
            ("Ama", "Serwaa", "JHS 2A", other_parent, "F"),
            ("Kojo", "Frimpong", "JHS 2A", other_parent, "M"),
            ("Nana", "Boateng", "JHS 2A", other_parent, "M"),
            ("Ekow", "Ansah", "JHS 3A", other_parent, "M"),
            ("Afia", "Asante", "JHS 3A", other_parent, "F"),
            ("Esi", "Arthur", "JHS 3A", other_parent, "F"),
            ("Kwadwo", "Boateng", "SHS 1A", other_parent, "M"),
            ("Akua", "Darko", "SHS 1A", other_parent, "F"),
            ("Kwame", "Owusu", "SHS 1A", other_parent, "M"),
            ("Yaw", "Antwi", "SHS 2A", other_parent, "M"),
            ("Esi", "Mensah", "SHS 2A", other_parent, "F"),
            ("Adjoa", "Quarshie", "SHS 2A", other_parent, "F"),
            ("Kwabena", "Owusu", "SHS 3A", other_parent, "M"),
            ("Adjoa", "Gyasi", "SHS 3A", other_parent, "F"),
            ("Kojo", "Darko", "SHS 3A", other_parent, "M"),
        ]
        students = []
        for index, (first, last, class_key, guardian, gender) in enumerate(student_names):
            user = None
            if (first, last) == ("Abena", "Frimpong"):
                user = make_user("student1", passwords["student1"],
                                 first, last, Profile.Role.STUDENT)
            school_class = classes[class_key]
            # Look up by name only, so re-running on an older database
            # never duplicates or moves an existing sample student.
            student, _ = Student.objects.get_or_create(
                first_name=first, last_name=last,
                defaults={
                    "user": user, "parent": guardian,
                    "school_class": school_class,
                    "gender": gender,
                    "date_of_birth": datetime.date(
                        2025 - (school_class.level + 5), 1, 15),
                    "admission_date": datetime.date(2025, 9, 2),
                },
            )
            if user and not student.user:
                student.user = user
                student.save(update_fields=["user"])
            Enrollment.objects.update_or_create(
                student=student, academic_year=year,
                defaults={"school_class": student.school_class,
                          "is_active": True},
            )
            students.append(student)

        for offset in range(5):
            day = today - datetime.timedelta(days=offset)
            for index, student in enumerate(students):
                status = "ABSENT" if (index + offset) % 11 == 0 else (
                    "LATE" if (index + offset) % 7 == 0 else "PRESENT")
                AttendanceRecord.objects.get_or_create(
                    student=student, date=day,
                    defaults={"school_class": student.school_class,
                              "status": status, "marked_by": admin},
                )

        for grade, minimum, remark in [
            ("A", 80, "Excellent"), ("B", 70, "Very good"),
            ("C", 60, "Good"), ("D", 50, "Pass"),
            ("E", 40, "Weak pass"), ("F", 0, "Fail"),
        ]:
            GradeRule.objects.get_or_create(
                grade=grade,
                defaults={"minimum_percentage": minimum, "remark": remark},
            )

        exam, _ = Examination.objects.get_or_create(
            name="End of Term Examination", term=term,
            defaults={"max_marks": Decimal("100"), "is_published": True,
                      "start_date": datetime.date(2025, 12, 8),
                      "end_date": datetime.date(2025, 12, 12)},
        )
        for s_index, student in enumerate(students):
            codes = SUBJECTS_BY_STAGE[student.school_class.stage][:4]
            for sub_index, code in enumerate(codes):
                marks = Decimal(str(55 + ((s_index * 7 + sub_index * 9) % 45)))
                Result.objects.get_or_create(
                    student=student, examination=exam, subject=subjects[code],
                    defaults={"marks_obtained": marks, "entered_by": admin},
                )

        for school_class in classes.values():
            FeeStructure.objects.get_or_create(
                school_class=school_class, term=term,
                defaults={"amount": FEE_BY_STAGE[school_class.stage],
                          "description": "Term 1 school fees"},
            )
        for index, student in enumerate(students):
            structure = FeeStructure.objects.filter(
                school_class=student.school_class, term=term).first()
            if structure and not Payment.objects.filter(
                    student=student, fee_structure=structure).exists():
                Payment.objects.create(
                    student=student, fee_structure=structure,
                    amount=(FEE_BY_STAGE[student.school_class.stage]
                            if index % 3 else Decimal("400.00")),
                    method=Payment.Method.MOBILE_MONEY,
                    reference=f"PAY-{index + 1:03d}",
                    received_by=admin,
                )

        timetable_rows = [
            ("Basic 1A", "ENG", teachers[4], "MON", "08:00", "09:00"),
            ("Basic 1A", "MATH", teachers[0], "MON", "09:00", "10:00"),
            ("JHS 1A", "MATH", teachers[0], "TUE", "08:00", "09:00"),
            ("JHS 1A", "ENG", teachers[1], "TUE", "09:00", "10:00"),
            ("JHS 3A", "SCI", teachers[7], "WED", "10:15", "11:15"),
            ("SHS 1A", "ICT", teachers[3], "THU", "08:00", "09:00"),
            ("SHS 3A", "MATH", teachers[0], "FRI", "08:00", "09:00"),
        ]
        for class_key, code, teacher, day, start, end in timetable_rows:
            entry = TimetableEntry(
                school_class=classes[class_key], subject=subjects[code],
                teacher=teacher, day=day,
                start_time=datetime.time.fromisoformat(start),
                end_time=datetime.time.fromisoformat(end),
                room=classes[class_key].room,
            )
            exists = TimetableEntry.objects.filter(
                school_class=entry.school_class, subject=entry.subject,
                day=day, start_time=entry.start_time).exists()
            if not exists:
                entry.full_clean()
                entry.save()

        Announcement.objects.get_or_create(
            title="End of term examinations",
            defaults={
                "body": "End of term examinations begin on 8 December. "
                        "Students should report by 7:30 a.m. with their materials.",
                "audience": Announcement.Audience.ALL,
                "category": Announcement.Category.EXAMINATION,
                "author": admin, "is_public": True,
            },
        )
        Announcement.objects.get_or_create(
            title="Inter-house sports day",
            defaults={
                "body": "Our inter-house sports day comes off this term. "
                        "Parents are warmly invited to attend.",
                "audience": Announcement.Audience.ALL,
                "category": Announcement.Category.EVENT,
                "author": admin, "is_public": True,
            },
        )

        # Ensure the sample announcements are visible on the public site
        # even when re-running against an older database.
        Announcement.objects.filter(
            title__in=["End of term examinations", "Inter-house sports day"]
        ).update(is_public=True, is_published=True)
        self.stdout.write(self.style.SUCCESS(
            "Initial data ready. Logins: admin / schooladmin / teacher1 / "
            "student1 / parent1 (passwords in README.md)."
        ))
