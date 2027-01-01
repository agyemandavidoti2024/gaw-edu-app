from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.forms import CreateLoginForm
from accounts.models import Profile
from core.models import log_audit
from core.permissions import (ADMIN, SCHOOL_ADMIN, admin_or_teacher,
                              get_role, management_required)

from .forms import TeacherForm
from .models import Teacher


@admin_or_teacher
def teacher_list(request):
    teachers = Teacher.objects.prefetch_related("teaching_assignments__subject")
    query = request.GET.get("q", "").strip()
    if query:
        teachers = teachers.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query)
            | Q(staff_id__icontains=query)
        )
    return render(request, "teachers/teacher_list.html", {
        "teachers": teachers, "query": query,
        "is_management": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
    })


@admin_or_teacher
def teacher_detail(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    return render(request, "teachers/teacher_detail.html", {
        "teacher": teacher,
        "assignments": teacher.teaching_assignments.select_related(
            "school_class", "subject"),
        "classes_in_charge": teacher.classes_in_charge.all(),
        "timetable": teacher.timetable_entries.select_related(
            "school_class", "subject"),
        "is_management": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
        # Contact details: management, or the teacher themselves.
        "can_see_contact": (
            get_role(request.user) in (ADMIN, SCHOOL_ADMIN)
            or getattr(request.user, "teacher_record", None) == teacher),
    })


@management_required
def teacher_create(request):
    form = TeacherForm(request.POST or None, request.FILES or None)
    login_form = CreateLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and login_form.is_valid():
        with transaction.atomic():
            teacher = form.save(commit=False)
            teacher.user = login_form.create_user(
                teacher.first_name, teacher.last_name, teacher.email, Profile.Role.TEACHER, is_active=teacher.is_active
            )
            teacher.save()
        log_audit(request.user, "teacher.create", f"{teacher.full_name} {teacher.staff_id}")
        messages.success(request, f"Teacher {teacher.full_name} registered as {teacher.staff_id}.")
        return redirect("teachers:detail", pk=teacher.pk)
    return render(request, "shared/form.html", {
        "title": "Register teacher", "form": form, "login_form": login_form,
        "back_url": "teachers:list", "multipart": True,
    })


@management_required
def teacher_edit(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    form = TeacherForm(request.POST or None, request.FILES or None, instance=teacher)
    if request.method == "POST" and form.is_valid():
        form.save()
        if teacher.user and teacher.user.is_active != teacher.is_active:
            teacher.user.is_active = teacher.is_active
            teacher.user.save(update_fields=["is_active"])
        messages.success(request, "Teacher record updated.")
        return redirect("teachers:detail", pk=teacher.pk)
    return render(request, "shared/form.html", {
        "title": f"Edit {teacher.full_name}", "form": form,
        "back_url": "teachers:list", "multipart": True,
    })


@management_required
@require_POST
def teacher_toggle_active(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    teacher.is_active = not teacher.is_active
    teacher.save(update_fields=["is_active"])
    if teacher.user:
        teacher.user.is_active = teacher.is_active
        teacher.user.save(update_fields=["is_active"])
    messages.success(
        request,
        f"{teacher.full_name} {'activated' if teacher.is_active else 'deactivated'}.",
    )
    return redirect("teachers:detail", pk=teacher.pk)
