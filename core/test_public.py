"""Tests for the public website, enquiries, settings and school admin role."""
import re

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from communications.models import Announcement

from .models import PublicEnquiry, SchoolProfile
from .tests import SchoolSystemTestCase, make_user


class PublicWebsiteTests(SchoolSystemTestCase):
    def test_public_pages_load_and_are_branded(self):
        for name in ["core:home", "core:about", "core:academics",
                     "core:admissions", "core:news_events", "core:contact"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, name)
            self.assertContains(response, "G.A.W School")
            self.assertContains(response, "Learn, Grow, Succeed")
            self.assertContains(response, "gaw-school-logo.png")
            self.assertNotContains(response, "Brightfield")
            self.assertNotContains(response, "Group Two")

    def test_home_shows_real_subjects_and_portal_login(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "Mathematics")
        self.assertContains(response, reverse("accounts:login"))

    def test_only_public_announcements_appear_on_website(self):
        Announcement.objects.create(
            title="Public open day", body="All are welcome.",
            audience="ALL", is_published=True, is_public=True)
        Announcement.objects.create(
            title="Internal staff note", body="Staff only.",
            audience="TEACHERS", is_published=True, is_public=False)
        response = self.client.get(reverse("core:news_events"))
        self.assertContains(response, "Public open day")
        self.assertNotContains(response, "Internal staff note")

    def test_admissions_enquiry_is_saved(self):
        response = self.client.post(reverse("core:admissions"), {
            "student_first_name": "Ama", "student_last_name": "Mensah",
            "full_name": "Efua Mensah", "guardian_relationship": "Mother",
            "email": "efua@example.com",
            "phone": "0244000111", "preferred_class": "JHS 1",
            "message": "Please send admission details.", "website_url": "",
        })
        # Applying enrols immediately and shows login details once.
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Save these login details now")
        enquiry = PublicEnquiry.objects.get()
        self.assertEqual(enquiry.kind, PublicEnquiry.Kind.ADMISSIONS)
        self.assertEqual(enquiry.status, PublicEnquiry.Status.NEW)
        self.assertEqual(enquiry.student_name, "Ama Mensah")
        self.assertEqual(enquiry.preferred_class, "JHS 1")
        self.assertIsNotNone(enquiry.enrolled_student)

    def test_contact_enquiry_is_saved_and_honeypot_blocks_bots(self):
        self.client.post(reverse("core:contact"), {
            "full_name": "Bot", "email": "bot@example.com", "phone": "",
            "subject": "Spam", "preferred_class": "", "message": "spam",
            "website_url": "http://spam.example",
        })
        self.assertEqual(PublicEnquiry.objects.count(), 0)
        response = self.client.post(reverse("core:contact"), {
            "full_name": "Kofi Boateng", "email": "kofi@example.com",
            "phone": "", "subject": "Question", "preferred_class": "",
            "message": "What are school hours?", "website_url": "",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PublicEnquiry.objects.count(), 1)

    def test_invalid_enquiry_is_rejected(self):
        response = self.client.post(reverse("core:contact"), {
            "full_name": "", "email": "not-an-email", "message": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PublicEnquiry.objects.count(), 0)

    def test_old_login_url_redirects_to_portal_login(self):
        response = self.client.get("/accounts/login/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/portal/login/")
        self.assertEqual(reverse("accounts:login"), "/portal/login/")
        self.assertEqual(reverse("core:dashboard"), "/portal/")

    def test_public_pages_hide_internal_records(self):
        """Public pages show courses, never people or money.

        Regression test: teacher/student/parent names, usernames and
        fee amounts from the portal must not leak onto the website.
        """
        Announcement.objects.create(
            title="Internal staff briefing", body="Staff only details.",
            audience="TEACHERS", is_published=True, is_public=False)
        private_strings = [
            "Ama Serwaa", "Kwame Mensah",          # teachers
            "Abena Frimpong", "Kofi Asante",       # students
            "Akosua Frimpong", "Kojo Asante",      # parents
            "teacher1", "student1", "parent1",     # usernames
            "850.00", "GH\u20b5",                  # fees / money
            "Internal staff briefing",             # non-public news
        ]
        for name in ["core:home", "core:about", "core:academics",
                     "core:admissions", "core:news_events", "core:contact"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, name)
            for private in private_strings:
                self.assertNotContains(response, private, msg_prefix=name)

    def test_academics_shows_subjects_grouped_by_stage(self):
        response = self.client.get(reverse("core:academics"))
        for text in ["Lower Primary", "Upper Primary",
                     "Junior High School", "Senior High School",
                     "Basic 1-3", "SHS 1-3",
                     "Subjects at this stage", "Mathematics", "English",
                     "JHS 1A"]:
            self.assertContains(response, text)

    def test_home_uses_landing_picture_without_metrics(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "/static/img/landing-hero.webp")
        self.assertContains(response, 'width="1600" height="1065"')
        self.assertContains(response, "raising their hands in a classroom")
        self.assertContains(response, "welcome-students.webp")
        self.assertContains(response, "Illustrative photos via")
        self.assertContains(response, "hero-overlay")
        self.assertContains(response, "Our stages of learning")
        self.assertContains(response, "Basic 1 to SHS 3")
        self.assertContains(response, "Secure school portal")
        # No metrics card on the landing page.
        for text in ["School at a glance", "Class levels",
                     "School stages", "Subjects taught",
                     ">Students</span>", ">Teachers</span>"]:
            self.assertNotContains(response, text)

    def test_static_urls_are_absolute_and_css_is_served(self):
        # Absolute URLs work from every route and in every browser;
        # relative "static/" URLs were a suspect in an unstyled
        # Brave rendering of the homepage.
        self.assertEqual(settings.STATIC_URL, "/static/")
        self.assertEqual(settings.MEDIA_URL, "/media/")
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'href="/static/css/app.css?v=5"')
        self.assertTrue(finders.find("css/app.css"))
        with override_settings(WHITENOISE_USE_FINDERS=True):
            css = Client().get("/static/css/app.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css["Content-Type"])

    def test_logo_images_have_dimension_attributes(self):
        # Width/height stop the crest exploding to natural size if
        # the stylesheet is ever delayed or blocked.
        response = self.client.get(reverse("core:home"))
        self.assertContains(
            response, 'class="logo-img" width="54" height="54"')
        self.assertContains(
            response, 'class="logo-img footer-logo" width="72" height="72"')
        login = self.client.get(reverse("accounts:login"))
        self.assertContains(
            login, 'class="logo-img" width="54" height="54"')

    def test_public_internal_links_resolve(self):
        hrefs = set()
        for name in ["core:home", "core:about", "core:academics",
                     "core:admissions", "core:news_events", "core:contact"]:
            html = self.client.get(reverse(name)).content.decode()
            hrefs.update(re.findall(r'href="(/[^"#]*)"', html))
        for href in sorted(hrefs):
            if href.startswith(("/static/", "/media/", "tel:", "mailto:")):
                continue
            response = self.client.get(href)
            self.assertIn(response.status_code, (200, 302), href)


class SchoolAdminAndSettingsTests(SchoolSystemTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.school_admin = make_user("schooladmin", Profile.Role.SCHOOL_ADMIN)

    def test_school_admin_can_manage_operations(self):
        self.client.force_login(self.school_admin)
        for name in ["core:dashboard", "students:list", "students:create",
                     "finance:dashboard", "core:enquiry_list",
                     "communications:announcement_create"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_school_admin_cannot_change_school_settings(self):
        self.client.force_login(self.school_admin)
        response = self.client.get(reverse("core:school_settings"))
        self.assertEqual(response.status_code, 302)

    def test_school_admin_can_view_report_card_and_calendar(self):
        self.client.force_login(self.school_admin)
        self.assertEqual(self.client.get(reverse(
            "examinations:report_card", args=[self.student.pk])).status_code, 200)
        self.assertEqual(self.client.get(
            reverse("core:academic_calendar")).status_code, 200)
        response = self.client.post(reverse("core:term_create"), {
            "academic_year": self.year.pk, "name": "Term 2",
            "start_date": "2026-01-12", "end_date": "2026-04-02",
        })
        self.assertEqual(response.status_code, 302)

    def test_teacher_cannot_view_enquiries(self):
        self.client.force_login(self.teacher_user)
        self.assertEqual(
            self.client.get(reverse("core:enquiry_list")).status_code, 302)

    def test_super_admin_updates_school_profile(self):
        self.client.force_login(self.admin)
        profile = SchoolProfile.load()
        response = self.client.post(reverse("core:school_settings"), {
            "name": "G.A.W School", "motto": "Knowledge and character",
            "tagline": profile.tagline, "introduction": profile.introduction,
            "about_text": profile.about_text,
            "academics_text": profile.academics_text,
            "admissions_text": profile.admissions_text,
            "activities_text": profile.activities_text,
            "contact_text": profile.contact_text,
            "address": "", "phone": "", "email": "", "website": "",
            "primary_color": "#3b3230", "accent_color": "#f0a13c",
            "admissions_open": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.client.logout()
        home = self.client.get(reverse("core:home"))
        self.assertContains(home, "Knowledge and character")

    def test_enquiry_handling_workflow(self):
        enquiry = PublicEnquiry.objects.create(
            kind=PublicEnquiry.Kind.CONTACT, full_name="Ama Owusu",
            email="ama@example.com", message="Hello")
        self.client.force_login(self.school_admin)
        self.assertContains(
            self.client.get(reverse("core:enquiry_list")), "Ama Owusu")
        response = self.client.post(
            reverse("core:enquiry_handled", args=[enquiry.pk]))
        self.assertEqual(response.status_code, 302)
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.status, PublicEnquiry.Status.HANDLED)
        self.assertEqual(enquiry.handled_by, self.school_admin)
        self.assertIsNotNone(enquiry.handled_at)

    def test_portal_navigation_links_resolve_for_admin(self):
        self.client.force_login(self.admin)
        html = self.client.get(reverse("core:dashboard")).content.decode()
        hrefs = sorted(set(re.findall(r'href="(/[^"#]*)"', html)))
        for href in hrefs:
            if href.startswith(("/static/", "/media/")):
                continue
            response = self.client.get(href)
            self.assertIn(response.status_code, (200, 302), href)
