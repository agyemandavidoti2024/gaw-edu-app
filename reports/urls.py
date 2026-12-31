from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.report_index, name="index"),
    path("students/", views.student_report, name="students"),
    path("teachers/", views.teacher_report, name="teachers"),
    path("attendance/", views.attendance_report, name="attendance"),
    path("performance/", views.performance_report, name="performance"),
    path("finance/", views.finance_report, name="finance"),
    path("outstanding/", views.outstanding_report, name="outstanding"),
]
