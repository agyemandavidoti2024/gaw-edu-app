from django.contrib import admin
from django.urls import include, path, re_path

from core.views import private_media
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/login/", RedirectView.as_view(url="/portal/login/", permanent=False)),
    path("portal/", include("accounts.urls")),
    path("accounts/", RedirectView.as_view(url="/portal/", permanent=False)),
    path("", include("core.urls")),
    path("students/", include("students.urls")),
    path("teachers/", include("teachers.urls")),
    path("portal/academics/", include("academics.urls")),
    path("attendance/", include("attendance.urls")),
    path("examinations/", include("examinations.urls")),
    path("finance/", include("finance.urls")),
    path("timetable/", include("timetable.urls")),
    path("communications/", include("communications.urls")),
    path("reports/", include("reports.urls")),
    # Uploaded files are served through an authorised view, never as
    # public static files: student/teacher photos are private.
    re_path(r"^media/(?P<path>.*)$", private_media, name="private_media"),
]
