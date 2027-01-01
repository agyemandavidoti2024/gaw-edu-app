from django.contrib import messages
from core.pagination import paginate
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.models import SchoolClass
from core.models import log_audit

from core.permissions import (ADMIN, SCHOOL_ADMIN, TEACHER,
                              admin_or_teacher, get_role,
                              management_required)

from .enrolment import (create_student_login, notify_new_student,
                        sync_enrollment)
from .forms import StudentForm, StudentLoginForm
from .models import Student


def _visible_students(request):
    role = get_role(request.user)
    from core.models import PublicEnquiry

    qs = Student.objects.select_related("school_class", "parent").annotate(
        applied_online=Exists(PublicEnquiry.objects.filter(
            enrolled_student=OuterRef("pk"))))
    if role == TEACHER:
        teacher = getattr(request.user, "teacher_record", None)
        if not teacher:
            return qs.none()
        class_ids = teacher.teaching_assignments.values_list("school_class_id", flat=True)
        charge_ids = teacher.classes_in_charge.values_list("id", flat=True)
        return qs.filter(Q(school_class_id__in=class_ids) | Q(school_class_id__in=charge_ids))
    return qs


@admin_or_teacher
def student_list(request):
    students = _visible_students(request)
    query = request.GET.get("q", "").strip()
    class_id = request.GET.get("class", "")
    status = request.GET.get("status", "")
    if query:
        students = students.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query)
            | Q(student_id__icontains=query)
        )
    if class_id.isdigit():
        students = students.filter(school_class_id=int(class_id))
    else:
        class_id = ""
    if status in {"active", "inactive"}:
        students = students.filter(is_active=(status == "active"))
    # School order first (Basic 1 ... Basic 6, JHS 1 ... SHS 3),
    # then stream and name, so class groups are unmistakable.
    students = students.order_by(
        "school_class__level", "school_class__stream",
        "last_name", "first_name")
    recent_students = _visible_students(request).order_by(
        "-created_at", "-id")[:5]
    classes = SchoolClass.objects.all()
    if get_role(request.user) == TEACHER:
        teacher = getattr(request.user, "teacher_record", None)
        if teacher:
            classes = classes.filter(
                Q(class_subjects__teacher=teacher)
                | Q(class_teacher=teacher)).distinct()
        else:
            classes = classes.none()
    page, querystring = paginate(request, students)
    return render(request, "students/student_list.html", {
        "students": page, "page_obj": page, "querystring": querystring,
        "student_count": page.paginator.count,
        "recent_students": recent_students,
        "query": query, "class_id": class_id,
        "status": status, "classes": classes,
        "is_admin": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
    })


@admin_or_teacher
def student_detail(request, pk):
    student = get_object_or_404(_visible_students(request), pk=pk)
    from finance.models import student_fee_balance

    return render(request, "students/student_detail.html", {
        "student": student,
        "results": student.results.select_related("subject", "examination"),
        "attendance": student.attendance_records.all()[:30],
        "attendance_rate": student.attendance_rate(),
        "average_score": student.average_score(published_only=False),
        "fee": student_fee_balance(student),
        "is_admin": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
    })


@management_required
def student_create(request):
    initial = {}
    class_id = request.GET.get("class", "")
    if class_id.isdigit():
        initial["school_class"] = int(class_id)
    form = StudentForm(request.POST or None, request.FILES or None,
                       initial=initial)
    login_form = StudentLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and login_form.is_valid():
        with transaction.atomic():
            student = form.save()
            sync_enrollment(student)
            credentials = None
            if login_form.cleaned_data.get("create_login"):
                credentials = create_student_login(student)
            notify_new_student(student, "administrator registration")
            log_audit(request.user, "student.create",
                      f"{student.full_name} {student.student_id}")
        if credentials:
            username, temporary_password = credentials
            return render(request, "core/student_credentials.html", {
                "student": student, "username": username,
                "temporary_password": temporary_password,
            })
        messages.success(
            request,
            f"{student.full_name} registered in {student.school_class} "
            f"as {student.student_id}.")
        return redirect("students:detail", pk=student.pk)
    return render(request, "shared/form.html", {
        "title": "Register student", "form": form, "login_form": login_form,
        "login_help": (
            "Tick the box and the system generates the student's "
            "username and a temporary password, shown once after "
            "saving so you can give them to the student."),
        "back_url": "students:list", "multipart": True,
    })


@management_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = StudentForm(request.POST or None, request.FILES or None, instance=student)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            if student.user and student.user.is_active != student.is_active:
                student.user.is_active = student.is_active
                student.user.save(update_fields=["is_active"])
            sync_enrollment(student)
        log_audit(request.user, "student.update", student.student_id)
        messages.success(
            request,
            f"{student.full_name} is now in {student.school_class}. "
            "Student record updated.")
        return redirect("students:detail", pk=student.pk)
    return render(request, "shared/form.html", {
        "title": f"Edit {student.full_name}", "form": form,
        "back_url": "students:list", "multipart": True,
    })


@management_required
@require_POST
def student_toggle_active(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if not student.is_active:
        # Reactivating must respect class capacity.
        active = student.school_class.students.filter(is_active=True).count()
        if active >= student.school_class.capacity:
            messages.error(request, f"{student.school_class} is full (capacity {student.school_class.capacity}); this student cannot be reactivated into it.")
            return redirect("students:detail", pk=student.pk)
    student.is_active = not student.is_active
    student.save(update_fields=["is_active"])
    from .enrolment import sync_enrollment
    sync_enrollment(student)
    if student.user:
        student.user.is_active = student.is_active
        student.user.save(update_fields=["is_active"])
    log_audit(request.user, "student.toggle_active",
              f"{student.student_id} active={student.is_active}")
    messages.success(
        request,
        f"{student.full_name} {'activated' if student.is_active else 'deactivated'}.",
    )
    return redirect("students:detail", pk=student.pk)
