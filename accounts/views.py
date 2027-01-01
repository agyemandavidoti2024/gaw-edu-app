from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from core.models import log_audit
from core.permissions import ADMIN, SCHOOL_ADMIN, PARENT, management_required, get_role

from .forms import CreateLoginForm, ParentForm, ProfileForm
from .models import ParentGuardian, Profile


class LoginView(auth_views.LoginView):
    """Portal login with brute-force throttling.

    After 10 failed attempts for the same username + IP address in
    15 minutes, further attempts are refused for a while. This makes
    guessing sample or student passwords impractical, while normal
    sign-in (and a few typos) is unaffected. Successful login clears
    the counter.
    """

    template_name = "accounts/login.html"

    def _throttle_key(self):
        from core.ratelimit import client_ip

        username = (self.request.POST.get("username") or "").strip().lower()
        return f"{username}|{client_ip(self.request)}"

    def post(self, request, *args, **kwargs):
        from core.ratelimit import is_rate_limited

        if is_rate_limited("login", self._throttle_key(), 10):
            form = self.get_form()
            form.add_error(
                None,
                "Too many failed sign-in attempts. Please wait "
                "15 minutes and try again, or ask the school office "
                "for help.")
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        from core.ratelimit import record_attempt

        if self.request.method == "POST":
            record_attempt("login", self._throttle_key(), 900)
        return super().form_invalid(form)

    def form_valid(self, form):
        from core.ratelimit import clear_attempts

        clear_attempts("login", self._throttle_key())
        return super().form_valid(form)


class LogoutView(auth_views.LogoutView):
    pass


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("core:dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)
        profile = getattr(self.request.user, "profile", None)
        if profile is not None and profile.must_change_password:
            profile.must_change_password = False
            profile.save(update_fields=["must_change_password", "updated_at"])
        log_audit(self.request.user, "password.change",
                  self.request.user.username)
        messages.success(self.request, "Your password has been changed.")
        return response


@login_required
def profile_view(request):
    profile = getattr(request.user, "profile", None)
    initial = {"first_name": request.user.first_name, "last_name": request.user.last_name,
               "email": request.user.email, "phone": profile.phone if profile else ""}
    form = ProfileForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        request.user.first_name = form.cleaned_data["first_name"]
        request.user.last_name = form.cleaned_data["last_name"]
        request.user.email = form.cleaned_data["email"]
        request.user.save(update_fields=["first_name", "last_name", "email"])
        if profile is not None:
            profile.phone = form.cleaned_data["phone"]
            profile.save(update_fields=["phone", "updated_at"])
        log_audit(request.user, "profile.update", request.user.username)
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html",
                  {"role": get_role(request.user), "form": form})


@management_required
def parent_list(request):
    parents = ParentGuardian.objects.prefetch_related("children")
    query = request.GET.get("q", "").strip()
    if query:
        parents = parents.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query)
            | Q(phone__icontains=query) | Q(email__icontains=query)
        )
    return render(request, "accounts/parent_list.html",
                  {"parents": parents, "query": query})


@management_required
def parent_create(request):
    form = ParentForm(request.POST or None)
    login_form = CreateLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and login_form.is_valid():
        with transaction.atomic():
            parent = form.save(commit=False)
            parent.user = login_form.create_user(
                parent.first_name, parent.last_name, parent.email, Profile.Role.PARENT, is_active=parent.is_active
            )
            parent.save()
        log_audit(request.user, "parent.create", parent.full_name)
        messages.success(request, f"Parent {parent.full_name} created.")
        return redirect("accounts:parent_list")
    return render(request, "shared/form.html", {
        "title": "Add parent/guardian", "form": form, "login_form": login_form,
        "back_url": "accounts:parent_list",
    })


@management_required
def parent_edit(request, pk):
    parent = get_object_or_404(ParentGuardian, pk=pk)
    form = ParentForm(request.POST or None, instance=parent)
    if request.method == "POST" and form.is_valid():
        form.save()
        if parent.user and parent.user.is_active != parent.is_active:
            parent.user.is_active = parent.is_active
            parent.user.save(update_fields=["is_active"])
        messages.success(request, "Parent record updated.")
        return redirect("accounts:parent_list")
    return render(request, "shared/form.html", {
        "title": f"Edit {parent.full_name}", "form": form,
        "back_url": "accounts:parent_list",
    })


@login_required
def parent_portal(request):
    if get_role(request.user) != PARENT:
        messages.error(request, "The parent portal is for parent accounts.")
        return redirect("core:dashboard")
    parent = getattr(request.user, "parent_record", None)
    children = parent.children.select_related("school_class") if parent else []
    return render(request, "accounts/parent_portal.html",
                  {"parent": parent, "children": children})


@login_required
def parent_child_detail(request, pk):
    """Parents may only open their own linked children."""
    from finance.models import student_fee_balance
    from students.models import Student

    if get_role(request.user) in (ADMIN, SCHOOL_ADMIN):
        student = get_object_or_404(Student, pk=pk)
    elif get_role(request.user) == PARENT:
        parent = getattr(request.user, "parent_record", None)
        if parent is None:
            # Never query parent=None: that would match orphan
            # students whose guardian record was deleted.
            messages.error(request, "No guardian record is linked to your account.")
            return redirect("core:dashboard")
        student = get_object_or_404(Student, pk=pk, parent=parent)
    else:
        messages.error(request, "You do not have permission to view that record.")
        return redirect("core:dashboard")
    return render(request, "accounts/child_detail.html", {
        "student": student,
        # Families only see published results (admins may preview all).
        "results": (student.results.all()
                    if get_role(request.user) in (ADMIN, SCHOOL_ADMIN)
                    else student.results.filter(
                        examination__is_published=True)
                    ).select_related("subject", "examination"),
        "attendance": student.attendance_records.all()[:30],
        "fee": student_fee_balance(student),
        "timetable": student.school_class.timetable_entries.select_related(
            "subject", "teacher"),
    })


# ---------------------------------------------------------------------------
# User / role management (Super Administrator) and parent invitation
# ---------------------------------------------------------------------------

from django.contrib.auth.models import User as AuthUser
from django.views.decorators.http import require_POST as _require_post

from core.permissions import admin_required


@admin_required
def user_list(request):
    users = AuthUser.objects.select_related("profile").order_by("username")
    return render(request, "accounts/user_list.html", {"users": users})


@admin_required
def user_create_admin(request):
    """Create a School Administrator with a one-time temp password."""
    from students.enrolment import generate_temporary_password

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        first = (request.POST.get("first_name") or "").strip()
        last = (request.POST.get("last_name") or "").strip()
        email = (request.POST.get("email") or "").strip()
        if not username or AuthUser.objects.filter(username=username).exists():
            messages.error(request, "Choose a username that is not taken.")
        else:
            temporary = generate_temporary_password()
            user = AuthUser.objects.create_user(
                username=username, password=temporary,
                first_name=first, last_name=last, email=email)
            Profile.objects.create(
                user=user, role=Profile.Role.SCHOOL_ADMIN,
                must_change_password=True)
            log_audit(request.user, "user.create_admin", username)
            response = render(request, "accounts/user_credentials.html", {
                "person_name": user.get_full_name() or username,
                "role_label": "School Administrator",
                "username": username, "temporary_password": temporary})
            response["Cache-Control"] = "no-store"
            return response
    return render(request, "accounts/user_create_admin.html")


@admin_required
@_require_post
def user_toggle_active(request, pk):
    user = get_object_or_404(AuthUser, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect("accounts:user_list")
    if user.is_active and getattr(user, "profile", None) and user.profile.role == Profile.Role.SUPER_ADMIN:
        others = AuthUser.objects.filter(is_active=True, profile__role=Profile.Role.SUPER_ADMIN).exclude(pk=user.pk).exists()
        if not others:
            messages.error(request, "You cannot deactivate the last active Super Administrator.")
            return redirect("accounts:user_list")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    log_audit(request.user, "user.toggle_active",
              f"{user.username} active={user.is_active}")
    messages.success(request, f"{user.username} "
                     f"{'activated' if user.is_active else 'deactivated'}.")
    return redirect("accounts:user_list")


@admin_required
@_require_post
def user_reset_password(request, pk):
    """Office password reset: new temp password shown once, audited."""
    from students.enrolment import generate_temporary_password

    user = get_object_or_404(AuthUser, pk=pk)
    temporary = generate_temporary_password()
    user.set_password(temporary)
    user.save(update_fields=["password"])
    profile = getattr(user, "profile", None)
    if profile is not None:
        profile.must_change_password = True
        profile.save(update_fields=["must_change_password", "updated_at"])
    log_audit(request.user, "user.reset_password", user.username)
    response = render(request, "accounts/user_credentials.html", {
        "person_name": user.get_full_name() or user.username,
        "role_label": profile.get_role_display() if profile else "User",
        "username": user.username, "temporary_password": temporary})
    response["Cache-Control"] = "no-store"
    return response


@management_required
@_require_post
def parent_invite_login(request, pk):
    """Create a portal login for an existing guardian (invitation).

    The office verifies the guardian's identity in person/by phone,
    then gives them the one-time temporary password shown here.
    The parent sees only their linked children.
    """
    from students.enrolment import generate_temporary_password

    parent = get_object_or_404(ParentGuardian, pk=pk)
    if parent.user_id:
        messages.info(request, f"{parent.full_name} already has a login: "
                               f"{parent.user.username}.")
        return redirect("accounts:parent_list")
    base = "".join(ch for ch in (parent.email.split("@")[0]
                                 if parent.email else
                                 f"{parent.first_name}.{parent.last_name}")
                   .lower() if ch.isalnum() or ch in "._-") or "parent"
    username, suffix = base, 2
    while AuthUser.objects.filter(username=username).exists():
        username = f"{base}{suffix}"
        suffix += 1
    temporary = generate_temporary_password()
    user = AuthUser.objects.create_user(
        username=username, password=temporary,
        first_name=parent.first_name, last_name=parent.last_name,
        email=parent.email or "")
    Profile.objects.create(user=user, role=Profile.Role.PARENT,
                           must_change_password=True)
    parent.user = user
    parent.save(update_fields=["user", "updated_at"])
    log_audit(request.user, "parent.invite_login",
              f"{parent.full_name} {username}")
    response = render(request, "accounts/user_credentials.html", {
        "person_name": parent.full_name, "role_label": "Parent/Guardian",
        "username": username, "temporary_password": temporary})
    response["Cache-Control"] = "no-store"
    return response
