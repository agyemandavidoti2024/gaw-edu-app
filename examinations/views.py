from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.models import ClassSubject, SchoolClass, Subject
from core.models import log_audit
from core.permissions import ADMIN, SCHOOL_ADMIN, PARENT, STUDENT, TEACHER, admin_or_teacher, management_required, get_role
from students.models import Student

from .forms import ExaminationForm, GradeRuleForm
from .models import Examination, GradeRule, Result, grade_for_percentage


@admin_or_teacher
def examination_list(request):
    return render(request, "examinations/examination_list.html", {
        "examinations": Examination.objects.select_related("term"),
        "is_admin": get_role(request.user) in (ADMIN, SCHOOL_ADMIN),
    })


@management_required
def examination_create(request):
    form = ExaminationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Examination created.")
        return redirect("examinations:list")
    return render(request, "shared/form.html", {
        "title": "Create examination", "form": form, "back_url": "examinations:list"})


@management_required
def grade_rule_list(request):
    form = GradeRuleForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Grading rule saved.")
        return redirect("examinations:grade_rules")
    return render(request, "examinations/grade_rules.html",
                  {"rules": GradeRule.objects.all(), "form": form})


@admin_or_teacher
def enter_marks(request):
    """Bulk marks entry. Teachers: only their assigned class+subject."""
    role = get_role(request.user)
    teacher = getattr(request.user, "teacher_record", None)
    assignments = ClassSubject.objects.select_related(
        "school_class", "subject", "teacher")
    if role == TEACHER:
        assignments = assignments.filter(teacher=teacher)

    exam_id = request.POST.get("examination") or request.GET.get("examination")
    exam_id = exam_id if str(exam_id).isdigit() else None
    assignment_id = request.POST.get("assignment") or request.GET.get("assignment")
    assignment_id = assignment_id if str(assignment_id).isdigit() else None
    examination = (Examination.objects.filter(pk=exam_id).first() if exam_id else None) or Examination.objects.first()
    assignment = (assignments.filter(pk=assignment_id).first() if assignment_id else None) or assignments.first()

    students = []
    if examination and assignment:
        students = list(Student.objects.filter(
            school_class=assignment.school_class, is_active=True))
        existing = {
            r.student_id: r.marks_obtained
            for r in Result.objects.filter(
                examination=examination, subject=assignment.subject)
        }
        for student in students:
            student.current_mark = existing.get(student.id, "")

    if request.method == "POST":
        # Never fall back to the first exam/assignment on POST: a
        # stale or tampered ID must error, not save marks elsewhere.
        examination = Examination.objects.filter(
            pk=int(exam_id)).first() if exam_id else None
        assignment = assignments.filter(
            pk=int(assignment_id)).first() if assignment_id else None
        if not examination or not assignment:
            messages.error(request, "Choose an examination and an assigned class/subject.")
            return redirect("examinations:enter_marks")
        errors, saved = [], 0
        students = list(Student.objects.filter(
            school_class=assignment.school_class, is_active=True))
        with transaction.atomic():
            for student in students:
                raw = (request.POST.get(f"mark_{student.id}") or "").strip()
                if raw == "":
                    continue
                try:
                    marks = Decimal(raw)
                except InvalidOperation:
                    errors.append(f"{student.full_name}: '{raw}' is not a number.")
                    continue
                if not marks.is_finite() or marks < 0 or marks > examination.max_marks:
                    errors.append(
                        f"{student.full_name}: marks must be between 0 and "
                        f"{examination.max_marks}.")
                    continue
                Result.objects.update_or_create(
                    student=student, examination=examination,
                    subject=assignment.subject,
                    defaults={"marks_obtained": marks, "entered_by": request.user},
                )
                saved += 1
        for error in errors:
            messages.error(request, error)
        if saved:
            log_audit(request.user, "results.enter",
                      f"{examination} {assignment.subject.code} ({saved})")
            messages.success(request, f"Saved marks for {saved} student(s).")
        return redirect(
            f"/examinations/enter-marks/?examination={examination.id}"
            f"&assignment={assignment.id}")

    return render(request, "examinations/enter_marks.html", {
        "examinations": Examination.objects.all(),
        "assignments": assignments,
        "examination": examination, "assignment": assignment,
        "students": students,
    })


@admin_or_teacher
def results_list(request):
    results = Result.objects.select_related("student", "subject", "examination")
    if get_role(request.user) == TEACHER:
        # Only results for a class+subject this teacher is assigned to
        # (not every class that happens to take the same subject).
        teacher = getattr(request.user, "teacher_record", None)
        if teacher:
            # One assignment must match BOTH class and subject;
            # separate joins would cross-match other combinations.
            from django.db.models import Exists, OuterRef

            results = results.filter(Exists(
                ClassSubject.objects.filter(
                    school_class=OuterRef("student__school_class"),
                    subject=OuterRef("subject"), teacher=teacher)))
        else:
            results = results.none()
    exam_id = request.GET.get("examination", "")
    class_id = request.GET.get("class", "")
    if exam_id.isdigit():
        results = results.filter(examination_id=int(exam_id))
    if class_id.isdigit():
        results = results.filter(student__school_class_id=int(class_id))
    return render(request, "examinations/results_list.html", {
        "results": results[:400],
        "examinations": Examination.objects.all(),
        "classes": SchoolClass.objects.all(),
        "exam_id": exam_id, "class_id": class_id,
    })


@login_required
def report_card(request, student_pk):
    """Printable report card. Students: self only. Parents: own children."""
    role = get_role(request.user)
    if role == STUDENT:
        student = get_object_or_404(
            Student, pk=student_pk, user=request.user)
    elif role == PARENT:
        parent = getattr(request.user, "parent_record", None)
        if parent is None:
            student = get_object_or_404(
                Student, pk=student_pk, user=request.user)
        else:
            student = get_object_or_404(Student, pk=student_pk, parent=parent)
    elif role in {ADMIN, SCHOOL_ADMIN}:
        student = get_object_or_404(Student, pk=student_pk)
    elif role == TEACHER:
        # Teachers: report cards only for students in classes they
        # teach or are in charge of.
        teacher = getattr(request.user, "teacher_record", None)
        if teacher is None:
            student = get_object_or_404(Student, pk=student_pk, user=request.user)
        else:
            from django.db.models import Q
            student = get_object_or_404(
                Student.objects.filter(
                    Q(school_class__class_subjects__teacher=teacher)
                    | Q(school_class__class_teacher=teacher)).distinct(),
                pk=student_pk)
    else:
        student = get_object_or_404(Student, pk=student_pk, user=request.user)

    exams = Examination.objects.all()
    if role in (STUDENT, PARENT):
        # Families only see published examinations/results.
        exams = exams.filter(is_published=True)
    exam_id = request.GET.get("examination", "")
    exam_id = exam_id if str(exam_id).isdigit() else ""
    examination = (
        (exams.filter(pk=exam_id).first() if exam_id else None)
        or exams.filter(results__student=student).first()
        or exams.first()
    )
    results = []
    total = average = None
    overall_grade = overall_remark = ""
    if examination:
        results = list(Result.objects.filter(
            student=student, examination=examination
        ).select_related("subject"))
        if results:
            total = sum(r.marks_obtained for r in results)
            average = round(
                float(sum(r.percentage for r in results)) / len(results), 1)
            overall_grade, overall_remark = grade_for_percentage(average)
    return render(request, "examinations/report_card.html", {
        "student": student, "examination": examination,
        "examinations": exams,
        "results": results, "total": total, "average": average,
        "overall_grade": overall_grade, "overall_remark": overall_remark,
        "attendance_rate": student.attendance_rate(),
    })


@management_required
def examination_edit(request, pk):
    examination = get_object_or_404(Examination, pk=pk)
    form = ExaminationForm(request.POST or None, instance=examination)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "examination.update", examination.name)
        messages.success(request, "Examination updated.")
        return redirect("examinations:list")
    return render(request, "shared/form.html", {
        "title": f"Edit {examination.name}", "form": form,
        "back_url": "examinations:list"})


@management_required
@require_POST
def examination_delete(request, pk):
    examination = get_object_or_404(Examination, pk=pk)
    if examination.results.exists():
        messages.error(request, "This examination has results and "
                                "cannot be deleted. Unpublish it instead.")
        return redirect("examinations:list")
    name = examination.name
    examination.delete()
    log_audit(request.user, "examination.delete", name)
    messages.success(request, f"Examination {name} deleted.")
    return redirect("examinations:list")


@management_required
def grade_rule_edit(request, pk):
    rule = get_object_or_404(GradeRule, pk=pk)
    form = GradeRuleForm(request.POST or None, instance=rule)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "grade_rule.update", rule.grade)
        messages.success(request, "Grading rule updated.")
        return redirect("examinations:grade_rules")
    return render(request, "shared/form.html", {
        "title": f"Edit grade {rule.grade}", "form": form,
        "back_url": "examinations:grade_rules"})


@management_required
@require_POST
def grade_rule_delete(request, pk):
    rule = get_object_or_404(GradeRule, pk=pk)
    grade = rule.grade
    rule.delete()
    log_audit(request.user, "grade_rule.delete", grade)
    messages.success(request, f"Grading rule {grade} deleted.")
    return redirect("examinations:grade_rules")
