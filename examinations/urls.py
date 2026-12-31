from django.urls import path

from . import views

app_name = "examinations"

urlpatterns = [
    path("", views.examination_list, name="list"),
    path("new/", views.examination_create, name="create"),
    path("<int:pk>/edit/", views.examination_edit, name="edit"),
    path("<int:pk>/delete/", views.examination_delete, name="delete"),
    path("grade-rules/", views.grade_rule_list, name="grade_rules"),
    path("grade-rules/<int:pk>/edit/", views.grade_rule_edit, name="grade_rule_edit"),
    path("grade-rules/<int:pk>/delete/", views.grade_rule_delete, name="grade_rule_delete"),
    path("enter-marks/", views.enter_marks, name="enter_marks"),
    path("results/", views.results_list, name="results"),
    path("report-card/<int:student_pk>/", views.report_card, name="report_card"),
]
