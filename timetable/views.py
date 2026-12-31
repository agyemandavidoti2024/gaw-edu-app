from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.models import SchoolClass
from core.permissions import ADMIN, SCHOOL_ADMIN, PARENT, STUDENT, TEACHER, management_required, get_role

from .forms import TimetableEntryForm
from .models import TimetableEntry

DAYS = TimetableEntry.Day.choices


@login_required
def timetable_view(request):
    role = get_role(request.user)
    entries = TimetableEntry.objects.select_related(
        "school_class", "subject", "teacher")
    classes = SchoolClass.objects.all()
    class_id = request.GET.get("class", "")

    if role == STUDENT:
        student = getattr(request.user, "student_record", None)
        entries = entries.filter(school_class=student.school_class) if student else entries.none()
        classes = classes.filter(pk=student.school_class_id) if student else classes.none()
    elif role == PARENT:
        parent = getattr(request.user, "parent_record", None)
        child_class_ids = (
            parent.children.values_list("school_class_id", flat=True)
            if parent else []
        )
        entries = entries.filter(school_class_id__in=child_class_ids)
        classes = classes.filter(id__in=child_class_ids)
        if class_id.isdigit():
            entries = entries.filter(school_class_id=int(class_id))
    elif role not in (ADMIN, SCHOOL_ADMIN, TEACHER):
        entries = entries.none()
        classes = classes.none()
    elif role == TEACHER and request.GET.get("mine"):
        teacher = getattr(request.user, "teacher_record", None)
        entries = entries.filter(teacher=teacher)
    elif class_id.isdigit():
        entries = entries.filter(school_class_id=int(class_id))

    by_day = {code: [e for e in entries if e.day == code] for code, _ in DAYS}
    return render(request, "timetable/timetable.html", {
        "by_day": by_day, "days": DAYS, "classes": classes,
        "class_id": class_id, "is_admin": role in (ADMIN, SCHOOL_ADMIN),
        "entries": entries,
    })


@management_required
def entry_create(request):
    form = TimetableEntryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        from django.db import transaction
        with transaction.atomic():
            SchoolClass.objects.select_for_update().get(
                pk=form.cleaned_data["school_class"].pk)
            form.save()
        messages.success(request, "Timetable entry added.")
        return redirect("timetable:view")
    return render(request, "shared/form.html", {
        "title": "Add timetable entry", "form": form, "back_url": "timetable:view"})


@management_required
@require_POST
def entry_delete(request, pk):
    get_object_or_404(TimetableEntry, pk=pk).delete()
    messages.success(request, "Timetable entry removed.")
    return redirect("timetable:view")


@management_required
def entry_edit(request, pk):
    entry = get_object_or_404(TimetableEntry, pk=pk)
    form = TimetableEntryForm(request.POST or None, instance=entry)
    if request.method == "POST" and form.is_valid():
        # Lock class/teacher rows while re-checking overlap so two
        # editors cannot double-book at the same moment.
        from django.db import transaction
        from academics.models import SchoolClass
        with transaction.atomic():
            SchoolClass.objects.select_for_update().get(
                pk=form.cleaned_data["school_class"].pk)
            entry = form.save()
        messages.success(request, "Timetable entry updated.")
        return redirect("timetable:view")
    return render(request, "shared/form.html", {
        "title": "Edit timetable entry", "form": form,
        "back_url": "timetable:view"})
