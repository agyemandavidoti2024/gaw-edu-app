import csv

from django.db.models import Avg, Count, F, FloatField, Q, Sum
from django.db.models.functions import Cast
from core.models import log_audit
from core.pagination import paginate
from django.http import HttpResponse
from django.shortcuts import render

from attendance.models import AttendanceRecord
from core.money import format_money, money
from core.permissions import (TEACHER, admin_or_teacher, get_role,
                              management_required)
from examinations.models import Result
from finance.models import Payment, student_fee_balance
from students.models import Student
from teachers.models import Teacher


def _safe_cell(value):
    """Stop spreadsheet formula injection from exported text.

    A name typed on the public form could start with = + - or @;
    Excel/Sheets would run it as a formula. Prefixing a quote makes
    the spreadsheet treat the cell as plain text.
    """
    if isinstance(value, str) and value.lstrip()[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def csv_response(filename, headers, rows, request=None):
    if request is not None:
        log_audit(request.user, 'report.export', filename)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(headers)
    writer.writerows([[_safe_cell(cell) for cell in row] for row in rows])
    return response


def _teacher_class_ids(user):
    teacher = getattr(user, "teacher_record", None)
    if not teacher:
        return []
    ids = set(teacher.teaching_assignments.values_list(
        "school_class_id", flat=True))
    ids.update(teacher.classes_in_charge.values_list("id", flat=True))
    return ids


@admin_or_teacher
def report_index(request):
    return render(request, "reports/index.html")


@management_required
def student_report(request):
    students = Student.objects.select_related("school_class", "parent")
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "students.csv",
            ["Student ID", "Name", "Class", "Gender", "Admission date",
             "Guardian", "Guardian phone", "Active"],
            [[s.student_id, s.full_name, s.school_class, s.get_gender_display(),
              s.admission_date, s.parent.full_name if s.parent else "",
              s.parent.phone if s.parent else "", s.is_active] for s in students],
        )
    return render(request, "reports/students.html", {"students": students})


@management_required
def teacher_report(request):
    teachers = Teacher.objects.prefetch_related("teaching_assignments")
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "teachers.csv",
            ["Staff ID", "Name", "Email", "Phone", "Qualification", "Assignments"],
            [[t.staff_id, t.full_name, t.email, t.phone, t.qualification,
              t.teaching_assignments.count()] for t in teachers],
        )
    return render(request, "reports/teachers.html", {"teachers": teachers})


@admin_or_teacher
def attendance_report(request):
    records = AttendanceRecord.objects.select_related("student", "school_class")
    if get_role(request.user) == TEACHER:
        records = records.filter(
            school_class_id__in=_teacher_class_ids(request.user))
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "attendance.csv",
            ["Date", "Student ID", "Student", "Class", "Status"],
            [[r.date, r.student.student_id, r.student.full_name,
              r.school_class, r.get_status_display()] for r in records],
        )
    by_class = (
        records.values("school_class__name", "school_class__stream")
        .annotate(
            total=Count("id"),
            present=Count("id", filter=Q(status__in=["PRESENT", "LATE"])),
            absent=Count("id", filter=Q(status="ABSENT")),
        )
        .order_by("school_class__name")
    )
    for row in by_class:
        row["rate"] = round(row["present"] * 100 / row["total"], 1) if row["total"] else 0
    page, querystring = paginate(request, records)
    return render(request, "reports/attendance.html",
                  {"by_class": by_class, "records": page,
                   "page_obj": page, "querystring": querystring})


@admin_or_teacher
def performance_report(request):
    results = Result.objects.select_related("student", "subject", "examination")
    if get_role(request.user) == TEACHER:
        teacher = getattr(request.user, "teacher_record", None)
        if teacher:
            from academics.models import ClassSubject
            from django.db.models import Exists, OuterRef

            results = results.filter(Exists(
                ClassSubject.objects.filter(
                    school_class=OuterRef("student__school_class"),
                    subject=OuterRef("subject"), teacher=teacher)))
        else:
            results = results.none()
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "results.csv",
            ["Student ID", "Student", "Class", "Examination", "Subject",
             "Marks", "Max", "Percentage", "Grade"],
            [[r.student.student_id, r.student.full_name, r.student.school_class,
              r.examination.name, r.subject.name, r.marks_obtained,
              r.examination.max_marks, round(float(r.percentage), 1), r.grade]
             for r in results],
        )
    subject_averages = (
        results.values("subject__name")
        .annotate(average=Avg(Cast(F("marks_obtained"), FloatField()) * 100.0 / Cast(F("examination__max_marks"), FloatField())), entries=Count("id"))
        .order_by("-average")
    )
    page, querystring = paginate(request, results)
    return render(request, "reports/performance.html", {
        "results": page, "page_obj": page, "querystring": querystring,
        "subject_averages": subject_averages,
    })


@management_required
def finance_report(request):
    payments = Payment.objects.select_related("student", "fee_structure")
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "payments.csv",
            ["Receipt", "Date", "Student ID", "Student", "Class", "Amount",
             "Method", "Reference"],
            [[p.receipt_number, p.payment_date, p.student.student_id,
              p.student.full_name, p.student.school_class,
              format_money(p.amount, thousands=False),
              p.get_method_display(), p.reference] for p in payments],
        )
    total = money(payments.aggregate(t=Sum("amount"))["t"])
    page, querystring = paginate(request, payments)
    return render(request, "reports/finance.html",
                  {"payments": page, "page_obj": page,
                   "querystring": querystring, "total": total})


@management_required
def outstanding_report(request):
    rows = []
    for student in Student.objects.filter(is_active=True).select_related("school_class"):
        fee = student_fee_balance(student)
        if fee["balance"] > 0:
            rows.append((student, fee))
    if request.GET.get("format") == "csv":
        log_audit(request.user, "report.export", request.path)
        return csv_response(
            "outstanding-balances.csv",
            ["Student ID", "Student", "Class", "Charged", "Paid", "Balance"],
            [[s.student_id, s.full_name, s.school_class,
              format_money(f["charged"], thousands=False),
              format_money(f["paid"], thousands=False),
              format_money(f["balance"], thousands=False)] for s, f in rows],
        )
    return render(request, "reports/outstanding.html", {"rows": rows})
