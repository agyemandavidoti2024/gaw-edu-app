import datetime

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from academics.models import SchoolClass
from core.models import log_audit
from core.permissions import ADMIN, TEACHER, admin_or_teacher, get_role
from students.models import Student

from .models import AttendanceRecord


def _teacher_class_ids(user):
    teacher = getattr(user, "teacher_record", None)
    if not teacher:
        return []
    ids = set(teacher.teaching_assignments.values_list("school_class_id", flat=True))
    ids.update(teacher.classes_in_charge.values_list("id", flat=True))
    return ids


@admin_or_teacher
def mark_attendance(request):
    role = get_role(request.user)
    classes = SchoolClass.objects.filter(is_active=True)
    if role == TEACHER:
        classes = classes.filter(id__in=_teacher_class_ids(request.user))

    class_id = request.POST.get("school_class") or request.GET.get("class")
    date_value = request.POST.get("date") or request.GET.get("date") or str(timezone.localdate())
    try:
        selected_date = datetime.date.fromisoformat(date_value)
    except ValueError:
        selected_date = timezone.localdate()
    school_class = (classes.filter(pk=int(class_id)).first()
                    if str(class_id).isdigit() else classes.first())

    students = []
    existing = {}
    if school_class:
        students = list(Student.objects.filter(
            school_class=school_class, is_active=True))
        existing = {
            r.student_id: r.status
            for r in AttendanceRecord.objects.filter(
                school_class=school_class, date=selected_date)
        }
        for student in students:
            student.current_status = existing.get(student.id, "PRESENT")

    if request.method == "POST":
        if selected_date > timezone.localdate():
            messages.error(request, "Attendance cannot be marked for a future date.")
            return redirect("attendance:mark")
        if not school_class:
            messages.error(request, "Choose a class you are assigned to.")
            return redirect("attendance:mark")
        saved = 0
        from django.db import transaction
        with transaction.atomic():
         for student in students:
                status = request.POST.get(f"status_{student.id}")
                if status not in AttendanceRecord.Status.values:
                    continue
                # update_or_create + the unique constraint prevents duplicates.
                AttendanceRecord.objects.update_or_create(
                    student=student, date=selected_date,
                    defaults={
                        "school_class": school_class,
                        "status": status,
                        "marked_by": request.user,
                    },
                )
                saved += 1
        log_audit(request.user, "attendance.mark",
                  f"{school_class} {selected_date} ({saved} records)")
        messages.success(request, f"Attendance saved for {saved} student(s) "
                                  f"in {school_class} on {selected_date}.")
        return redirect(f"/attendance/?class={school_class.id}&date={selected_date}")

    return render(request, "attendance/mark.html", {
        "classes": classes, "school_class": school_class,
        "students": students, "selected_date": selected_date,
        "statuses": AttendanceRecord.Status.choices,
    })


@admin_or_teacher
def attendance_list(request):
    role = get_role(request.user)
    records = AttendanceRecord.objects.select_related("student", "school_class")
    if role == TEACHER:
        records = records.filter(school_class_id__in=_teacher_class_ids(request.user))
    class_id = request.GET.get("class", "")
    date_value = request.GET.get("date", "")
    month = request.GET.get("month", "")
    if class_id.isdigit():
        records = records.filter(school_class_id=int(class_id))
    if date_value:
        try:
            records = records.filter(
                date=datetime.date.fromisoformat(date_value))
        except ValueError:
            messages.error(request, "Use a valid date (YYYY-MM-DD).")
    if month:  # YYYY-MM
        try:
            year, mon = month.split("-")
            records = records.filter(date__year=int(year), date__month=int(mon))
        except (ValueError, AttributeError):
            messages.error(request, "Use month format YYYY-MM.")
    summary = {
        "total": records.count(),
        "present": records.filter(status="PRESENT").count(),
        "absent": records.filter(status="ABSENT").count(),
        "late": records.filter(status="LATE").count(),
    }
    classes = SchoolClass.objects.filter(is_active=True)
    if role == TEACHER:
        classes = classes.filter(id__in=_teacher_class_ids(request.user))
    return render(request, "attendance/list.html", {
        "records": records[:300], "classes": classes,
        "class_id": class_id, "date_value": date_value, "month": month,
        "summary": summary,
    })
