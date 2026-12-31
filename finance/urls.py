from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.finance_dashboard, name="dashboard"),
    path("fee-structures/new/", views.fee_structure_create, name="fee_create"),
    path("payments/", views.payment_list, name="payment_list"),
    path("fee-structures/<int:pk>/edit/", views.fee_structure_edit, name="fee_edit"),
    path("fee-structures/<int:pk>/delete/", views.fee_structure_delete, name="fee_delete"),
    path("payments/new/", views.payment_create, name="payment_create"),
    path("payments/<int:pk>/edit/", views.payment_edit, name="payment_edit"),
    path("payments/<int:pk>/delete/", views.payment_delete, name="payment_delete"),
    path("payments/<int:pk>/receipt/", views.receipt, name="receipt"),
]
