from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.models import AcademicYear, log_audit
from core.permissions import (ADMIN, SCHOOL_ADMIN, TEACHER, admin_or_teacher,
                              get_role, management_required)

from .forms import ClassSubjectForm, SchoolClassForm, SubjectForm
from .models import ClassSubject, Enrollment, SchoolClass, Subject


@admin_or_teacher
def class_list(request):
    """Classes grouped by stage, with an optional ?stage= filter."""
    classes = SchoolClass.objects.select_related("class_teacher").annotate(
        students_count=Count("students", filter=Q(students__is_active=True))
    )
    if get_role(request.user) == TEACHER:
        teacher = getattr(request.user, "teacher_record", None)
        classes = classes.filter(
            Q(class_subjects__teacher=teacher)
            | Q(class_teacher=teacher)).distinct() if teacher else classes.none()
    selected_stage = request.GET.get("stage", "")
    if selected_stage in SchoolClass.Stage.values:
        classes = classes.filter(stage=selected_stage)
    else:
        selected_stage = ""
    # Group in school order: Lower Primary, Upper Primary, JHS, SHS.
    grouped_classes = []
    for stage in SchoolClass.Stage:
        stage_classes = [c for c in classes if c.stage == stage.value]
        if stage_classes:
            grouped_classes.append(
                {"stage": stage, "label": stage.label, "classes": stage_classes})
    return render(request, "academics/class_list.html", {
        "grouped_classes": grouped_classes,
        "stages": SchoolClass.Stage.choices,
        "selected_stage": selected_stage,
    })


@admin_or_teacher
def class_detail(request, pk):
    from core.models import PublicEnquiry

    classes = SchoolClass.objects.all()
    if get_role(request.user) == TEACHER:
        # Teachers only open rosters for classes they teach or lead,
        # matching the student list scoping.
        teacher = getattr(request.user, "teacher_record", None)
        classes = classes.filter(
            Q(class_subjects__teacher=teacher)
            | Q(class_teacher=teacher)).distinct() if teacher else classes.none()
    school_class = get_object_or_404(classes, pk=pk)
    students = school_class.students.filter(is_active=True).annotate(
        applied_online=Exists(PublicEnquiry.objects.filter(
            enrolled_student=OuterRef("pk"),
            status=PublicEnquiry.Status.NEW)),
    ).order_by("last_name", "first_name")
    return render(request, "academics/class_detail.html", {
        "school_class": school_class,
        "students": students,
        "class_subjects": school_class.class_subjects.select_related("subject", "teacher"),
        "all_classes": SchoolClass.objects.exclude(pk=pk),
        "is_admin": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
    })


@management_required
def class_create(request):
    form = SchoolClassForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        school_class = form.save()
        messages.success(request, f"Class {school_class} created.")
        return redirect("academics:class_detail", pk=school_class.pk)
    return render(request, "shared/form.html", {
        "title": "Create class", "form": form, "back_url": "academics:class_list"})


@management_required
def class_edit(request, pk):
    school_class = get_object_or_404(SchoolClass, pk=pk)
    form = SchoolClassForm(request.POST or None, instance=school_class)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Class updated.")
        return redirect("academics:class_detail", pk=pk)
    return render(request, "shared/form.html", {
        "title": f"Edit {school_class}", "form": form,
        "back_url": "academics:class_list"})


@management_required
@require_POST
def class_delete(request, pk):
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if school_class.students.exists():
        messages.error(request, "Cannot delete a class that still has students. "
                                "Move or deactivate the students first.")
        return redirect("academics:class_detail", pk=pk)
    try:
        name = str(school_class)
        school_class.delete()
        messages.success(request, f"Class {name} deleted.")
    except ProtectedError:
        messages.error(request, "This class is referenced by other records and "
                                "cannot be deleted safely.")
        return redirect("academics:class_detail", pk=pk)
    return redirect("academics:class_list")


@management_required
@require_POST
def class_promote(request, pk):
    """Promote all active students of a class to a target class."""
    source = get_object_or_404(SchoolClass, pk=pk)
    target_id = request.POST.get("target_class", "")
    target = (SchoolClass.objects.filter(pk=int(target_id)).first()
              if str(target_id).isdigit() else None)
    if target is None or not target.is_active or target.pk == source.pk:
        messages.error(request, "Choose a different active target class.")
        return redirect("academics:class_detail", pk=pk)
    if target.level < source.level:
        messages.error(request, "Students cannot be promoted to a lower class level.")
        return redirect("academics:class_detail", pk=pk)
    students = list(source.students.filter(is_active=True))
    current_year = AcademicYear.objects.filter(is_current=True).first()
    with transaction.atomic():
        target = SchoolClass.objects.select_for_update().get(pk=target.pk)
        if target.students.filter(is_active=True).count() + len(students) > target.capacity:
            messages.error(request, f"{target} does not have capacity for {len(students)} more student(s).")
            return redirect("academics:class_detail", pk=pk)
        for student in students:
            student.school_class = target
            student.save(update_fields=["school_class"])
            if current_year:
                Enrollment.objects.update_or_create(
                    student=student, academic_year=current_year,
                    defaults={"school_class": target, "is_active": True},
                )
        log_audit(request.user, "class.promote",
                  f"{len(students)} students {source} -> {target}")
    messages.success(request, f"Promoted {len(students)} student(s) from {source} to {target}.")
    return redirect("academics:class_detail", pk=target.pk)


@admin_or_teacher
def subject_list(request):
    subjects = Subject.objects.prefetch_related("class_subjects__school_class")
    return render(request, "academics/subject_list.html", {"subjects": subjects})


@management_required
def subject_create(request):
    form = SubjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Subject created.")
        return redirect("academics:subject_list")
    return render(request, "shared/form.html", {
        "title": "Create subject", "form": form, "back_url": "academics:subject_list"})


@management_required
def subject_edit(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    form = SubjectForm(request.POST or None, instance=subject)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Subject updated.")
        return redirect("academics:subject_list")
    return render(request, "shared/form.html", {
        "title": f"Edit {subject.name}", "form": form,
        "back_url": "academics:subject_list"})


@management_required
@require_POST
def subject_delete(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    try:
        subject.delete()
        messages.success(request, "Subject deleted.")
    except ProtectedError:
        messages.error(request, "This subject has results or timetable entries "
                                "and cannot be deleted safely.")
    return redirect("academics:subject_list")


@admin_or_teacher
def assignment_list(request):
    assignments = ClassSubject.objects.select_related(
        "school_class", "subject", "teacher")
    return render(request, "academics/assignment_list.html",
                  {"assignments": assignments})


@management_required
def assignment_create(request):
    form = ClassSubjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Teaching assignment created.")
        return redirect("academics:assignment_list")
    return render(request, "shared/form.html", {
        "title": "Assign subject and teacher to a class", "form": form,
        "back_url": "academics:assignment_list"})


@management_required
@require_POST
def assignment_delete(request, pk):
    get_object_or_404(ClassSubject, pk=pk).delete()
    messages.success(request, "Assignment removed.")
    return redirect("academics:assignment_list")


@management_required
def assignment_edit(request, pk):
    assignment = get_object_or_404(ClassSubject, pk=pk)
    form = ClassSubjectForm(request.POST or None, instance=assignment)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "assignment.update", str(assignment))
        messages.success(request, "Teaching assignment updated.")
        return redirect("academics:assignment_list")
    return render(request, "shared/form.html", {
        "title": "Edit teaching assignment", "form": form,
        "back_url": "academics:assignment_list"})
