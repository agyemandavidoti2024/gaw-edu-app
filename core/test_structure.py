"""Tests for the Basic 1 to SHS 3 structure, branding and seed data."""
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.urls import reverse

from academics.forms import SchoolClassForm
from academics.models import SchoolClass, Subject
from students.models import Student
from teachers.models import Teacher

from .tests import SchoolSystemTestCase


class ClassStageTests(SchoolSystemTestCase):
    def test_stage_for_level_covers_basic_1_to_shs_3(self):
        expected = (
            [SchoolClass.Stage.LOWER_PRIMARY] * 3
            + [SchoolClass.Stage.UPPER_PRIMARY] * 3
            + [SchoolClass.Stage.JUNIOR_HIGH] * 3
            + [SchoolClass.Stage.SENIOR_HIGH] * 3
        )
        actual = [SchoolClass.stage_for_level(level) for level in range(1, 13)]
        self.assertEqual(actual, expected)

    def test_classes_order_by_level_then_stream(self):
        SchoolClass.objects.create(
            name="SHS 1", stream="A",
            stage=SchoolClass.Stage.SENIOR_HIGH, level=10)
        SchoolClass.objects.create(
            name="Basic 1", stream="B",
            stage=SchoolClass.Stage.LOWER_PRIMARY, level=1)
        SchoolClass.objects.create(
            name="Basic 1", stream="A",
            stage=SchoolClass.Stage.LOWER_PRIMARY, level=1)
        names = [str(c) for c in SchoolClass.objects.all()]
        self.assertLess(names.index("Basic 1A"), names.index("Basic 1B"))
        self.assertLess(names.index("Basic 1B"), names.index("JHS 1A"))
        self.assertLess(names.index("JHS 1A"), names.index("SHS 1A"))

    def test_class_list_stage_filter(self):
        SchoolClass.objects.create(
            name="Basic 1", stream="A",
            stage=SchoolClass.Stage.LOWER_PRIMARY, level=1)
        SchoolClass.objects.create(
            name="SHS 1", stream="A",
            stage=SchoolClass.Stage.SENIOR_HIGH, level=10)
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("academics:class_list") + "?stage=SENIOR_HIGH")
        self.assertContains(response, "SHS 1A")
        self.assertNotContains(response, "Basic 1A")
        self.assertContains(response, "Senior High School (SHS 1-3)")

    def test_class_form_accepts_stream_and_rejects_wrong_stage(self):
        valid = SchoolClassForm(data={
            "name": "Basic 1", "stream": "B",
            "stage": SchoolClass.Stage.LOWER_PRIMARY, "level": 1,
            "capacity": 40, "room": "", "class_teacher": "",
            "is_active": "on",
        })
        self.assertTrue(valid.is_valid(), valid.errors)
        invalid = SchoolClassForm(data={
            "name": "Basic 1", "stream": "C",
            "stage": SchoolClass.Stage.SENIOR_HIGH, "level": 1,
            "capacity": 40, "room": "", "class_teacher": "",
            "is_active": "on",
        })
        self.assertFalse(invalid.is_valid())
        self.assertIn("stage", invalid.errors)


class SeedStructureTests(SchoolSystemTestCase):
    def test_seed_creates_basic_1_to_shs_3_structure_idempotently(self):
        call_command("seed_initial_data", verbosity=0)
        expected_names = [
            "Basic 1", "Basic 2", "Basic 3", "Basic 4", "Basic 5",
            "Basic 6", "JHS 1", "JHS 2", "JHS 3",
            "SHS 1", "SHS 2", "SHS 3",
        ]
        seeded = SchoolClass.objects.filter(name__in=expected_names, stream="A")
        self.assertEqual(
            [c.name for c in seeded.order_by("level")], expected_names)
        for school_class in seeded:
            self.assertEqual(
                school_class.stage,
                SchoolClass.stage_for_level(school_class.level))
            self.assertTrue(school_class.class_subjects.exists())
        # Ghana-appropriate subjects by stage are present.
        codes = set(Subject.objects.values_list("code", flat=True))
        self.assertTrue(
            {"ENG", "MATH", "SCI", "SOC", "OWOP", "RME", "GHL", "CRE",
             "ICT", "FRE"} <= codes)
        # Sample students are spread across all four stages.
        stages_with_students = set(
            Student.objects.values_list("school_class__stage", flat=True))
        self.assertEqual(stages_with_students, set(SchoolClass.Stage.values))

        counts = (SchoolClass.objects.count(), Student.objects.count(),
                  Teacher.objects.count(), Subject.objects.count())
        call_command("seed_initial_data", verbosity=0)
        self.assertEqual(counts, (SchoolClass.objects.count(),
                                  Student.objects.count(),
                                  Teacher.objects.count(),
                                  Subject.objects.count()))


class BrandingTests(SchoolSystemTestCase):
    def test_logo_asset_exists(self):
        self.assertIsNotNone(finders.find("img/gaw-school-logo.png"))

    def test_public_pages_use_school_name_and_stages(self):
        academics = self.client.get(reverse("core:academics"))
        for text in ("G.A.W School", "Basic 1 to SHS 3", "Lower Primary",
                     "Upper Primary", "Junior High School",
                     "Senior High School", "Learn, Grow, Succeed",
                     "gaw-school-logo.png"):
            self.assertContains(academics, text)
        admissions = self.client.get(reverse("core:admissions"))
        self.assertContains(admissions, "Basic 1 to SHS 3")
        self.assertContains(admissions, "JHS 1-3")
        self.assertContains(admissions, "SHS 1-3")

    def test_portal_login_uses_platform_name(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "G.A.W EDU APP")
        self.assertContains(response, "G.A.W School")
        self.assertContains(response, "Learn, Grow, Succeed")
