from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "core"

from django.http import JsonResponse

def health_check(request):
    return JsonResponse({"status": "ok", "service": "G.A.W EDU APP"})

urlpatterns = [
    path("healthz/", health_check, name="healthz"),
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("academics/", views.academics, name="academics"),
    path("admissions/", views.admissions, name="admissions"),
    path("news-events/", views.news_events, name="news_events"),
    path("contact/", views.contact, name="contact"),
    path("portal/", views.dashboard, name="dashboard"),
    path("dashboard/", RedirectView.as_view(pattern_name="core:dashboard", permanent=False)),
    path("portal/school-settings/", views.school_settings, name="school_settings"),
    path("portal/academic-calendar/", views.academic_calendar, name="academic_calendar"),
    path("portal/academic-calendar/years/new/", views.academic_year_create, name="academic_year_create"),
    path("portal/academic-calendar/years/<int:pk>/edit/", views.academic_year_edit, name="academic_year_edit"),
    path("portal/academic-calendar/terms/new/", views.term_create, name="term_create"),
    path("portal/academic-calendar/terms/<int:pk>/edit/", views.term_edit, name="term_edit"),
    path("portal/enquiries/", views.enquiry_list, name="enquiry_list"),
    path("portal/enquiries/<int:pk>/", views.enquiry_detail, name="enquiry_detail"),
    path("portal/enquiries/<int:pk>/handled/", views.enquiry_mark_handled, name="enquiry_handled"),
    path("portal/enquiries/<int:pk>/enrol/", views.enquiry_enrol, name="enquiry_enrol"),
    path("portal/enquiries/<int:pk>/confirm/", views.enquiry_confirm, name="enquiry_confirm"),
    path("portal/enquiries/<int:pk>/reject/", views.enquiry_reject, name="enquiry_reject"),
    path("portal/enquiries/<int:pk>/withdraw/", views.enquiry_withdraw, name="enquiry_withdraw"),
]
