from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("password-change/", views.PasswordChangeView.as_view(), name="password_change"),
    path("profile/", views.profile_view, name="profile"),
    path("parents/", views.parent_list, name="parent_list"),
    path("parents/new/", views.parent_create, name="parent_create"),
    path("parents/<int:pk>/edit/", views.parent_edit, name="parent_edit"),
    path("parents/<int:pk>/invite-login/", views.parent_invite_login, name="parent_invite"),
    path("users/", views.user_list, name="user_list"),
    path("users/new-admin/", views.user_create_admin, name="user_create_admin"),
    path("users/<int:pk>/toggle-active/", views.user_toggle_active, name="user_toggle"),
    path("users/<int:pk>/reset-password/", views.user_reset_password, name="user_reset"),
    path("parent-portal/", views.parent_portal, name="parent_portal"),
    path("parent-portal/children/<int:pk>/", views.parent_child_detail, name="child_detail"),
]
