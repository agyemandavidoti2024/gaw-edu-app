import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from academics.models import ClassSubject, SchoolClass, Subject
from accounts.models import ParentGuardian
from attendance.models import AttendanceRecord
from communications.models import Announcement
from core.money import ZERO, money
from core.permissions import (ADMIN, PARENT, SCHOOL_ADMIN, STUDENT, TEACHER,
                              admin_required, get_role, management_required)
from examinations.models import Result
from finance.models import FeeStructure, Payment, finance_summary, student_fee_balance
from students.models import Student
from teachers.models import Teacher

from .forms import (AcademicYearForm, AdmissionsApplicationForm,
                    EnrolStudentForm, PublicEnquiryForm,
                    SchoolProfileForm, TermForm)
from .models import (AcademicYear, AuditLog, PublicEnquiry,
                     SchoolProfile, Term, log_audit)


def _announcements_for(role):
    audience_map = {
        TEACHER: ["ALL", "TEACHERS"],
        STUDENT: ["ALL", "STUDENTS"],
        PARENT: ["ALL", "PARENTS"],
    }
    qs = Announcement.objects.filter(is_published=True)
    if role in audience_map:
        qs = qs.filter(audience__in=audience_map[role])
    elif role not in (ADMIN, SCHOOL_ADMIN):
        qs = qs.filter(audience="ALL")
    return qs[:5]



# ---------------------------------------------------------------------------
# Public website
# ---------------------------------------------------------------------------

def _public_news(limit=None):
    # Public means published, marked public AND for everyone: a
    # teachers-only notice must never reach the public website even
    # if the public box was ticked by mistake.
    qs = Announcement.objects.filter(
        is_published=True, is_public=True, audience="ALL")
    return qs[:limit] if limit else qs


def _enquiry_view(request, kind, template, extra=None,
                  form_class=PublicEnquiryForm):
    """Shared admissions/contact handling: validate, save, confirm."""
    # Rate limit by IP address, not only by session: scripts can
    # drop cookies to get a fresh session, but not a fresh IP.
    from core.ratelimit import client_ip, is_rate_limited, record_attempt

    ip = client_ip(request)
    sent = request.session.get("enquiries_sent", 0)
    form = form_class(request.POST or None)
    if request.method == "POST":
        if sent >= 5 or is_rate_limited("enquiry-ip", ip, 10):
            messages.error(request, "Too many enquiries. Please try again later.")
        elif form.is_valid():
            enquiry = form.save(commit=False)
            enquiry.kind = kind
            enquiry.save()
            record_attempt("enquiry-ip", ip, 3600)
            request.session["enquiries_sent"] = sent + 1
            if kind == PublicEnquiry.Kind.ADMISSIONS:
                messages.success(
                    request,
                    "Thank you. Your admissions application has been "
                    "received. The school office will review it and "
                    "contact the parent/guardian using the details "
                    "provided.",
                )
            else:
                messages.success(
                    request,
                    "Thank you. Your enquiry has been received and the "
                    "school office will respond using the details you "
                    "provided.",
                )
            return redirect(request.path)
    context = {"form": form}
    if extra:
        context.update(extra)
    return render(request, template, context)


# The four school stages, in order, used on the public Academics page.
SCHOOL_STAGES = [
    ("LOWER_PRIMARY", "Lower Primary", "Basic 1-3",
     "Strong foundations in literacy, numeracy and good learning habits."),
    ("UPPER_PRIMARY", "Upper Primary", "Basic 4-6",
     "Broader subjects and growing independence before Junior High School."),
    ("JUNIOR_HIGH", "Junior High School", "JHS 1-3",
     "Preparation for the BECE and for Senior High School."),
    ("SENIOR_HIGH", "Senior High School", "SHS 1-3",
     "Core subjects with elective programmes confirmed by the school office."),
]


def _subjects_by_stage():
    """Subject names taught at each stage, for the public website.

    This reads only the subject and the stage of the class it is taught
    to. Teacher assignments are internal school records, so teacher
    names are deliberately never loaded for public pages.
    """
    rows = (
        ClassSubject.objects.filter(
            school_class__is_active=True, subject__is_active=True)
        .values("school_class__stage", "subject__name")
        .distinct()
        .order_by("subject__name")
    )
    subjects = {stage: [] for stage, *_ in SCHOOL_STAGES}
    for row in rows:
        stage = row["school_class__stage"]
        if stage in subjects:
            subjects[stage].append(row["subject__name"])
    return subjects


def _stage_groups():
    """Public stage information: class names and subjects only.

    Privacy rule: the public website shows what the school teaches,
    never who teaches it or who attends. So this query asks the
    database only for class name, stream, stage and level -- no class
    teachers, students, fees or results are loaded at all.
    """
    classes = (
        SchoolClass.objects.filter(is_active=True)
        .order_by("level", "name", "stream")
        .values("name", "stream", "stage", "level")
    )
    subjects = _subjects_by_stage()
    groups = []
    for stage, title, class_range, description in SCHOOL_STAGES:
        groups.append({
            "stage": stage, "title": title, "class_range": class_range,
            "description": description,
            "classes": [
                f"{c['name']}{c['stream']}".strip()
                for c in classes if c["stage"] == stage
            ],
            "subjects": subjects[stage],
        })
    return groups


def _public_highlights(stage_groups):
    """Safe public highlights instead of student/teacher headcounts."""
    subject_names = {
        name for group in stage_groups for name in group["subjects"]}
    return {
        "stages": len(stage_groups),
        "class_levels": "Basic 1-SHS 3",
        "subjects": len(subject_names),
    }


def home(request):
    stage_groups = _stage_groups()
    return render(request, "public/home.html", {
        "news": _public_news(3),
        "stage_groups": stage_groups,
    })


def about(request):
    stage_groups = _stage_groups()
    return render(request, "public/about.html", {
        "stage_groups": stage_groups,
        "highlights": _public_highlights(stage_groups),
    })


def academics(request):
    return render(request, "public/academics.html", {
        "stage_groups": _stage_groups(),
    })


class _DuplicateApplication(Exception):
    pass


class _ClassFull(Exception):
    pass


def admissions(request):
    """Public admissions application.

    Presentation mode (default): apply with typed guardian name,
    receive username/temporary password once, log in immediately;
    admin confirms afterwards. Approval mode (School settings ->
    admissions_require_approval, recommended for real use): the
    student record and login stay inactive until an administrator
    confirms admission; rejection deactivates them permanently.
    """
    from students.enrolment import (create_student_login,
                                    get_or_create_guardian,
                                    notify_new_student, sync_enrollment)

    from core.ratelimit import client_ip, is_rate_limited, record_attempt

    ip = client_ip(request)
    sent = request.session.get("enquiries_sent", 0)
    form = AdmissionsApplicationForm(request.POST or None)
    if request.method == "POST":
        if not SchoolProfile.load().admissions_open:
            messages.error(
                request,
                "Admissions applications are closed at the moment. "
                "Please contact the school office.")
        elif sent >= 5 or is_rate_limited("application-ip", ip, 20):
            messages.error(
                request,
                "Too many applications. "
                "Please try again later or contact the school office.")
        elif form.is_valid():
            data = form.cleaned_data
            # Count duplicates/probes too, so the duplicate message
            # cannot be used to test unlimited name+phone pairs.
            record_attempt("application-ip", ip, 3600)
            if is_rate_limited("application-phone", data["phone"], 10):
                messages.error(
                    request,
                    "Too many applications for this guardian phone "
                    "number. Please contact the school office.")
                return render(request, "public/admissions.html",
                              {"form": form})
            record_attempt("application-phone", data["phone"], 86400)
            school_class = SchoolClass.objects.filter(
                is_active=True, name=data["preferred_class"]
            ).order_by("stream").first()
            if school_class is None:
                messages.error(
                    request,
                    "That class is not available yet. Please contact "
                    "the school office.")
            else:
                duplicate_key = "|".join([
                    data["student_first_name"].strip().lower(),
                    data["student_last_name"].strip().lower(),
                    str(school_class.pk), data["phone"].strip()])
                require_approval = (
                    SchoolProfile.load().admissions_require_approval)
                try:
                    with transaction.atomic():
                        # Lock the class row so concurrent applications
                        # cannot both pass the capacity check.
                        locked_class = (SchoolClass.objects
                                        .select_for_update()
                                        .get(pk=school_class.pk))
                        duplicate = (
                            Student.objects.filter(
                                first_name__iexact=data["student_first_name"].strip(),
                                last_name__iexact=data["student_last_name"].strip(),
                                school_class=locked_class,
                                parent__phone=data["phone"].strip(),
                                is_active=True).exists()
                            or PublicEnquiry.objects.filter(
                                duplicate_key=duplicate_key,
                                status__in=[PublicEnquiry.Status.NEW,
                                            PublicEnquiry.Status.ENROLLED]
                            ).exists())
                        if duplicate:
                            raise _DuplicateApplication
                        if locked_class.students.filter(
                                is_active=True).count() >= locked_class.capacity:
                            raise _ClassFull
                        guardian = get_or_create_guardian(
                            data["full_name"],
                            data["guardian_relationship"],
                            data["phone"], data["email"],
                            mutate_existing=False)
                        student = Student.objects.create(
                            first_name=data["student_first_name"].strip(),
                            last_name=data["student_last_name"].strip(),
                            school_class=locked_class,
                            parent=guardian,
                            # Approval mode: record exists but is not
                            # an active student until admin confirms.
                            is_active=not require_approval,
                        )
                        sync_enrollment(student)
                        credentials = create_student_login(student)
                        if require_approval and student.user_id:
                            student.user.is_active = False
                            student.user.save(update_fields=["is_active"])
                        enquiry = form.save(commit=False)
                        enquiry.kind = PublicEnquiry.Kind.ADMISSIONS
                        enquiry.status = PublicEnquiry.Status.NEW
                        enquiry.enrolled_student = student
                        enquiry.duplicate_key = duplicate_key
                        enquiry.save()
                        notify_new_student(student, "online application")
                        log_audit(
                            None, "application.create",
                            f"{student.full_name} {student.student_id} "
                            f"into {student.school_class}"
                            + (" (pending approval)" if require_approval else ""))
                except _DuplicateApplication:
                    messages.error(
                        request,
                        "An application for this student in "
                        f"{school_class} with this guardian phone number "
                        "already exists, so no new account was created. "
                        "Please log in with the details you saved, or "
                        "contact the school office if you need help.")
                except _ClassFull:
                    messages.error(
                        request,
                        f"{school_class} is full at the moment. Please "
                        "contact the school office about a place.")
                except IntegrityError:
                    # Database duplicate guard caught a concurrent submit.
                    messages.error(
                        request,
                        "An application for this student already exists, "
                        "so no new account was created. Please contact "
                        "the school office if you need help.")
                else:
                    request.session["enquiries_sent"] = sent + 1
                    if require_approval:
                        # No credentials are shown: the login stays
                        # inactive until the office confirms admission
                        # and issues login details.
                        return render(
                            request, "public/application_pending.html",
                            {"student": student})
                    username, temporary_password = credentials
                    response = render(
                        request, "public/application_success.html", {
                            "student": student, "username": username,
                            "temporary_password": temporary_password,
                        })
                    response["Cache-Control"] = "no-store"
                    return response
    return render(request, "public/admissions.html", {"form": form})


def news_events(request):
    return render(request, "public/news_events.html", {"news": _public_news()})


def contact(request):
    return _enquiry_view(request, PublicEnquiry.Kind.CONTACT, "public/contact.html")


# ---------------------------------------------------------------------------
# School settings and enquiry inbox (portal)
# ---------------------------------------------------------------------------

@admin_required
def school_settings(request):
    profile = SchoolProfile.load()
    form = SchoolProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "school_profile.update", profile.name)
        messages.success(request, "School settings saved. The public website has been updated.")
        return redirect("core:school_settings")
    return render(request, "shared/form.html", {
        "title": "School settings", "form": form,
        "back_url": "core:dashboard", "multipart": True,
    })


@management_required
def enquiry_list(request):
    enquiries = PublicEnquiry.objects.all()
    kind = request.GET.get("kind", "")
    status = request.GET.get("status", "")
    if kind in PublicEnquiry.Kind.values:
        enquiries = enquiries.filter(kind=kind)
    if status in PublicEnquiry.Status.values:
        enquiries = enquiries.filter(status=status)
    from core.pagination import paginate
    page, querystring = paginate(request, enquiries)
    return render(request, "core/enquiry_list.html", {
        "enquiries": page, "page_obj": page, "querystring": querystring, "kind": kind, "status": status,
        "new_count": PublicEnquiry.objects.filter(status=PublicEnquiry.Status.NEW).count(),
    })


@management_required
def enquiry_detail(request, pk):
    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    return render(request, "core/enquiry_detail.html", {"enquiry": enquiry})


@management_required
@require_POST
def enquiry_mark_handled(request, pk):
    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    if enquiry.status != PublicEnquiry.Status.NEW:
        messages.error(request, "This enquiry has already been decided or handled; its status was not changed.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if (enquiry.kind == PublicEnquiry.Kind.ADMISSIONS
            and enquiry.enrolled_student_id):
        # An application must be confirmed or rejected; "handled"
        # must never leave an unreviewed student/login active.
        messages.error(
            request,
            "Confirm or reject this application instead of marking "
            "it handled, so the student account is decided properly.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    enquiry.status = PublicEnquiry.Status.HANDLED
    enquiry.handled_by = request.user
    enquiry.handled_at = timezone.now()
    enquiry.save(update_fields=["status", "handled_by", "handled_at"])
    log_audit(request.user, "enquiry.handled", f"{enquiry.get_kind_display()} #{enquiry.pk}")
    messages.success(request, "Enquiry marked as handled.")
    return redirect("core:enquiry_list")


@management_required
def enquiry_enrol(request, pk):
    """Turn an admissions application into an enrolled student + login.

    Only Super/School Administrators may do this. In one transaction
    it creates the guardian record, the student, the current-year
    enrollment and a student portal account, then marks the
    application ENROLLED so it cannot be enrolled twice. The
    temporary password is shown once on the confirmation page.
    """
    from students.enrolment import (create_student_login,
                                    get_or_create_guardian,
                                    notify_new_student, sync_enrollment)

    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    if enquiry.kind != PublicEnquiry.Kind.ADMISSIONS:
        messages.error(request, "Only admissions applications can be enrolled.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.status in (PublicEnquiry.Status.REJECTED,
                          PublicEnquiry.Status.WITHDRAWN):
        messages.error(
            request,
            "This application was rejected/withdrawn and cannot be "
            "enrolled. Ask the family to apply again if appropriate.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.enrolled_student_id or enquiry.status == PublicEnquiry.Status.ENROLLED:
        messages.error(
            request,
            "This application has already been enrolled"
            + (f" as {enquiry.enrolled_student.full_name} "
               f"({enquiry.enrolled_student.student_id})."
               if enquiry.enrolled_student_id else "."))
        return redirect("core:enquiry_detail", pk=enquiry.pk)

    initial = {
        "student_first_name": enquiry.student_first_name,
        "student_last_name": enquiry.student_last_name,
        "guardian_name": enquiry.full_name,
        "guardian_relationship": enquiry.guardian_relationship,
        "guardian_phone": enquiry.phone,
        "guardian_email": enquiry.email,
    }
    # Preselect the class matching the level applied for, if it exists.
    preferred = SchoolClass.objects.filter(
        is_active=True, name=enquiry.preferred_class).order_by("stream").first()
    if preferred:
        initial["school_class"] = preferred.pk
    form = EnrolStudentForm(request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            # Re-check under a row lock so a double submit (or two
            # administrators at once) cannot enrol the same
            # application twice.
            locked = (PublicEnquiry.objects.select_for_update()
                      .get(pk=enquiry.pk))
            if locked.enrolled_student_id or \
                    locked.status == PublicEnquiry.Status.ENROLLED:
                messages.error(
                    request, "This application has already been enrolled.")
                return redirect("core:enquiry_detail", pk=enquiry.pk)
            from academics.models import SchoolClass as _SC
            school_class = _SC.objects.select_for_update().get(pk=data["school_class"].pk)
            if school_class.students.filter(is_active=True).count() >= school_class.capacity:
                messages.error(request, f"{school_class} is full (capacity {school_class.capacity}). Choose another class or stream.")
                return redirect("core:enquiry_enrol", pk=enquiry.pk)
            if Student.objects.filter(first_name__iexact=data["student_first_name"], last_name__iexact=data["student_last_name"], school_class=school_class, is_active=True).exists():
                messages.error(request, "A student with this name is already active in that class. Check for a duplicate before enrolling.")
                return redirect("core:enquiry_enrol", pk=enquiry.pk)
            data["school_class"] = school_class
            guardian = get_or_create_guardian(
                data["guardian_name"], data["guardian_relationship"],
                data["guardian_phone"], data["guardian_email"])
            student = Student.objects.create(
                first_name=data["student_first_name"],
                last_name=data["student_last_name"],
                gender=data["gender"],
                date_of_birth=data["date_of_birth"],
                school_class=data["school_class"],
                parent=guardian,
            )
            sync_enrollment(student)
            credentials = create_student_login(student)
            locked.status = PublicEnquiry.Status.ENROLLED
            locked.handled_by = request.user
            locked.handled_at = timezone.now()
            locked.enrolled_student = student
            locked.save(update_fields=[
                "status", "handled_by", "handled_at", "enrolled_student"])
            notify_new_student(student, "administrator enrolment")
            # Audit the enrolment, never the temporary password.
            log_audit(request.user, "enquiry.enrol",
                      f"{student.full_name} {student.student_id} "
                      f"into {student.school_class}")
        username, temporary_password = credentials
        return render(request, "core/student_credentials.html", {
            "student": student, "username": username,
            "temporary_password": temporary_password,
        })
    return render(request, "core/enquiry_enrol.html",
                  {"enquiry": enquiry, "form": form})


@management_required
@require_POST
def enquiry_confirm(request, pk):
    """Administrator confirms a new application (admission).

    The student could already log in from the moment they applied;
    confirming simply records that the school office has reviewed
    and admitted them.
    """
    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    if enquiry.kind != PublicEnquiry.Kind.ADMISSIONS or \
            not enquiry.enrolled_student_id:
        messages.error(request, "This is not a student application to confirm.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.status == PublicEnquiry.Status.ENROLLED:
        messages.info(request, "This admission has already been confirmed.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.status != PublicEnquiry.Status.NEW:
        messages.error(request, "Only a new application can be confirmed. Rejected, withdrawn or handled applications cannot be reactivated here.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    with transaction.atomic():
        enquiry = PublicEnquiry.objects.select_for_update().get(pk=enquiry.pk)
        if enquiry.status != PublicEnquiry.Status.NEW:
            messages.error(request, "This application was already decided.")
            return redirect("core:enquiry_detail", pk=enquiry.pk)
        student = enquiry.enrolled_student
        if not student.is_active:
            # Approval mode: confirmation activates student + login.
            student.is_active = True
            student.save(update_fields=["is_active", "updated_at"])
            if student.user_id:
                student.user.is_active = True
                student.user.save(update_fields=["is_active"])
            from students.enrolment import sync_enrollment
            sync_enrollment(student)
        enquiry.status = PublicEnquiry.Status.ENROLLED
        enquiry.handled_by = request.user
        enquiry.handled_at = timezone.now()
        enquiry.save(update_fields=["status", "handled_by", "handled_at"])
    log_audit(request.user, "application.confirm",
              f"{enquiry.enrolled_student.full_name} "
              f"{enquiry.enrolled_student.student_id}")
    messages.success(
        request,
        f"Admission confirmed for {enquiry.enrolled_student.full_name} "
        f"in {enquiry.enrolled_student.school_class}.")
    return redirect("core:enquiry_detail", pk=enquiry.pk)


@management_required
def enquiry_reject(request, pk):
    """Reject a NEW application: deactivate student record and login.

    The record is kept for audit/history but the student leaves the
    active roster, frees class capacity, and can no longer log in.
    Confirmed admissions must use Withdraw instead.
    """
    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    if enquiry.kind != PublicEnquiry.Kind.ADMISSIONS:
        messages.error(request, "Only admissions applications can be rejected.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.status == PublicEnquiry.Status.ENROLLED:
        messages.error(
            request,
            "This admission is already confirmed. Use Withdraw "
            "admission if the student is leaving.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if enquiry.status in (PublicEnquiry.Status.REJECTED,
                          PublicEnquiry.Status.WITHDRAWN):
        messages.info(request, "This application has already been decided.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if request.method == "POST":
        reason = (request.POST.get("reason") or "").strip()
        _decide_application(request, enquiry,
                            PublicEnquiry.Status.REJECTED, reason)
        messages.success(request, "Application rejected. The student "
                                  "record and login have been deactivated.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    return render(request, "core/enquiry_decide.html", {
        "enquiry": enquiry, "action": "Reject application",
        "warning": "The student will be removed from the active class "
                   "roster and their portal login will be deactivated."})


@management_required
def enquiry_withdraw(request, pk):
    """Withdraw a confirmed admission (student leaving the school)."""
    enquiry = get_object_or_404(PublicEnquiry, pk=pk)
    if enquiry.status != PublicEnquiry.Status.ENROLLED:
        messages.error(request, "Only a confirmed admission can be withdrawn.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    if request.method == "POST":
        reason = (request.POST.get("reason") or "").strip()
        _decide_application(request, enquiry,
                            PublicEnquiry.Status.WITHDRAWN, reason)
        messages.success(request, "Admission withdrawn. The student "
                                  "record and login have been deactivated.")
        return redirect("core:enquiry_detail", pk=enquiry.pk)
    return render(request, "core/enquiry_decide.html", {
        "enquiry": enquiry, "action": "Withdraw admission",
        "warning": "The student will be removed from the active class "
                   "roster and their portal login will be deactivated. "
                   "Historical records are kept."})


def _decide_application(request, enquiry, status, reason):
    from academics.models import Enrollment
    from communications.models import Notification

    with transaction.atomic():
        locked = (PublicEnquiry.objects.select_for_update()
                  .get(pk=enquiry.pk))
        student = locked.enrolled_student
        locked.status = status
        locked.decision_reason = reason
        locked.handled_by = request.user
        locked.handled_at = timezone.now()
        locked.save(update_fields=["status", "decision_reason",
                                   "handled_by", "handled_at"])
        if student is not None:
            student.is_active = False
            student.save(update_fields=["is_active", "updated_at"])
            if student.user_id:
                student.user.is_active = False
                student.user.save(update_fields=["is_active"])
            Enrollment.objects.filter(student=student).update(is_active=False)
            # Tell management + class teacher (never the student).
            from students.enrolment import notify_new_student  # noqa: F401
            recipients = set()
            from django.contrib.auth.models import User
            from accounts.models import Profile
            recipients.update(User.objects.filter(
                is_active=True, profile__role__in=[
                    Profile.Role.SUPER_ADMIN,
                    Profile.Role.SCHOOL_ADMIN]).values_list("id", flat=True))
            teacher = getattr(student.school_class, "class_teacher", None)
            if teacher is not None and teacher.user_id:
                recipients.add(teacher.user_id)
            recipients.discard(student.user_id)
            Notification.objects.bulk_create([
                Notification(
                    user_id=uid,
                    title=f"Application {status.lower()}: "
                          f"{student.full_name} ({student.school_class})",
                    message=(reason or "Decided by the school office."))
                for uid in sorted(recipients)])
        log_audit(request.user, f"application.{status.lower()}",
                  f"#{locked.pk} "
                  + (f"{student.full_name} {student.student_id}"
                     if student else locked.full_name)
                  + (f" — {reason}" if reason else ""))


@login_required
def dashboard(request):
    role = get_role(request.user)
    today = timezone.localdate()
    context = {"role": role, "today": today,
               "announcements": _announcements_for(role),
               "notifications": request.user.notifications.all()[:5],
               "new_enquiries_count": PublicEnquiry.objects.filter(
                   status=PublicEnquiry.Status.NEW).count()
               if role in (ADMIN, SCHOOL_ADMIN) else 0}

    if role == STUDENT:
        student = getattr(request.user, "student_record", None)
        context.update({
            "student": student,
            "results": student.results.filter(examination__is_published=True).select_related("subject", "examination")[:10] if student else [],
            "attendance_rate": student.attendance_rate() if student else None,
            "recent_attendance": student.attendance_records.all()[:10] if student else [],
            "subjects": student.school_class.class_subjects.select_related(
                "subject") if student else [],
            "fee": student_fee_balance(student) if student else None,
            "timetable": student.school_class.timetable_entries.select_related(
                "subject", "teacher").order_by(
                    "day", "start_time") if student else [],
        })
        return render(request, "core/student_dashboard.html", context)

    if role == PARENT:
        parent = getattr(request.user, "parent_record", None)
        children = list(parent.children.select_related("school_class")) if parent else []
        for child in children:
            child.fee = student_fee_balance(child)
        context.update({"parent": parent, "children": children})
        return render(request, "core/parent_dashboard.html", context)

    if role == TEACHER:
        teacher = getattr(request.user, "teacher_record", None)
        assignments = (
            teacher.teaching_assignments.select_related(
                "school_class", "subject").order_by(
                "school_class__level", "subject__name")
            if teacher else []
        )
        classes_in_charge = (
            teacher.classes_in_charge.order_by("level", "stream")
            if teacher else []
        )
        # My classes = classes I teach + classes I am in charge of.
        class_ids = {a.school_class_id for a in assignments}
        class_ids.update(c.id for c in classes_in_charge)
        # Students who just applied online into one of my classes,
        # newest first, so a new arrival is impossible to miss.
        new_students = (
            Student.objects.filter(
                school_class_id__in=class_ids, is_active=True,
                admissions_enquiries__kind=PublicEnquiry.Kind.ADMISSIONS,
                admissions_enquiries__status=PublicEnquiry.Status.NEW,
            ).select_related("school_class").distinct()
            .order_by("-created_at", "-id")[:5]
            if teacher else []
        )
        context.update({
            "teacher": teacher,
            "assignments": assignments,
            "classes_in_charge": classes_in_charge,
            "new_students": new_students,
            "student_count": Student.objects.filter(
                school_class_id__in=class_ids, is_active=True).count(),
            "timetable": teacher.timetable_entries.select_related(
                "school_class", "subject").order_by(
                "day", "start_time") if teacher else [],
            "recent_results": [],
        })
        return render(request, "core/teacher_dashboard.html", context)

    if role not in (ADMIN, SCHOOL_ADMIN):
        # Fail closed: an account with no/invalid Profile role must
        # never fall through to the administrator dashboard.
        messages.error(
            request,
            "Your account has no school role yet. Please ask the "
            "school office to complete your account setup.")
        return render(request, "accounts/profile.html", {"role": role})

    # Administrator dashboard — every figure calculated from the database.
    attendance_today = AttendanceRecord.objects.filter(date=today)
    present = attendance_today.filter(status__in=["PRESENT", "LATE"]).count()
    total_marked = attendance_today.count()
    # Current-term totals only, reconciling with student balances;
    # earlier terms are arrears, not current outstanding.
    _summary = finance_summary()
    charged_total = _summary["charged"]
    fees_collected = _summary["collected"]

    last_7 = []
    for offset in range(6, -1, -1):
        day = today - datetime.timedelta(days=offset)
        records = AttendanceRecord.objects.filter(date=day)
        marked = records.count()
        rate = (
            round(records.filter(status__in=["PRESENT", "LATE"]).count() * 100 / marked, 1)
            if marked else 0
        )
        last_7.append({"label": day.strftime("%a"), "rate": rate})

    context.update({
        "total_students": Student.objects.filter(is_active=True).count(),
        "total_teachers": Teacher.objects.filter(is_active=True).count(),
        "total_parents": ParentGuardian.objects.filter(is_active=True).count(),
        "total_classes": SchoolClass.objects.filter(is_active=True).count(),
        "total_subjects": Subject.objects.filter(is_active=True).count(),
        "attendance_rate_today": round(present * 100 / total_marked, 1) if total_marked else None,
        "fees_charged": charged_total,
        "fees_collected": fees_collected,
        "fees_outstanding": _summary["outstanding"],
        "recent_students": Student.objects.select_related(
            "school_class").order_by("-created_at", "-id")[:6],
        "new_applications": PublicEnquiry.objects.filter(
            kind=PublicEnquiry.Kind.ADMISSIONS,
            status=PublicEnquiry.Status.NEW,
        ).select_related("enrolled_student__school_class")[:5],
        "recent_activity": AuditLog.objects.select_related("user")[:8],
        "class_sizes": list(
            SchoolClass.objects.filter(is_active=True).order_by(
                "level", "stream").annotate(
                students_count=Count("students", filter=Q(students__is_active=True))
            ).values("name", "stream", "students_count")
        ),
        "attendance_chart": last_7,
        "upcoming_events": Announcement.objects.filter(
            is_published=True, category="EVENT",
            event_date__gte=timezone.localdate()).order_by("event_date")[:5],
    })
    return render(request, "core/admin_dashboard.html", context)


@management_required
def academic_calendar(request):
    return render(request, "core/academic_calendar.html", {
        "years": AcademicYear.objects.prefetch_related("terms"),
    })


@management_required
def academic_year_create(request):
    form = AcademicYearForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data.get("is_current"):
                AcademicYear.objects.exclude(
                    pk=form.instance.pk).update(is_current=False)
            year = form.save()
        log_audit(request.user, "academic_year.create", year.name)
        messages.success(request, f"Academic year {year.name} created.")
        return redirect("core:academic_calendar")
    return render(request, "shared/form.html", {
        "title": "Add academic year", "form": form,
        "back_url": "core:academic_calendar"})


@management_required
def academic_year_edit(request, pk):
    year = get_object_or_404(AcademicYear, pk=pk)
    form = AcademicYearForm(request.POST or None, instance=year)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data.get("is_current"):
                AcademicYear.objects.exclude(
                    pk=form.instance.pk).update(is_current=False)
            year = form.save()
        messages.success(request, "Academic year updated.")
        return redirect("core:academic_calendar")
    return render(request, "shared/form.html", {
        "title": f"Edit {year.name}", "form": form,
        "back_url": "core:academic_calendar"})


@management_required
def term_create(request):
    form = TermForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data.get("is_current"):
                Term.objects.exclude(
                    pk=form.instance.pk).update(is_current=False)
            term = form.save()
        log_audit(request.user, "term.create", str(term))
        messages.success(request, f"Term {term} created.")
        return redirect("core:academic_calendar")
    return render(request, "shared/form.html", {
        "title": "Add term", "form": form,
        "back_url": "core:academic_calendar"})


@management_required
def term_edit(request, pk):
    term = get_object_or_404(Term, pk=pk)
    form = TermForm(request.POST or None, instance=term)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data.get("is_current"):
                Term.objects.exclude(
                    pk=form.instance.pk).update(is_current=False)
            term = form.save()
        messages.success(request, "Term updated.")
        return redirect("core:academic_calendar")
    return render(request, "shared/form.html", {
        "title": f"Edit {term}", "form": form,
        "back_url": "core:academic_calendar"})


def private_media(request, path):
    """Serve uploaded files with authorisation (private media).

    School logo/hero images (media/school/) are public. Student and
    teacher photos are personal data: only management, the person
    themselves, a linked parent, or a teacher of the student's class
    may fetch them. Anonymous or wrong-role requests get 404, so the
    response does not even confirm the photo exists. In production,
    point MEDIA_ROOT at persistent private storage (or swap the
    default storage backend for private object storage); this view
    keeps working either way because it reads through Django storage.
    """
    import mimetypes

    from django.core.files.storage import default_storage
    from django.http import FileResponse, Http404

    # Normalise and refuse path traversal outside the media root.
    clean = path.replace("\\", "/").lstrip("/")
    if ".." in clean.split("/") or not default_storage.exists(clean):
        raise Http404("File not found.")

    if not clean.startswith("school/"):
        role = get_role(request.user)
        allowed = role in (ADMIN, SCHOOL_ADMIN)
        student = Student.objects.filter(photo=clean).first()
        teacher = Teacher.objects.filter(photo=clean).first() if not student else None
        if student is not None and not allowed:
            if role == STUDENT:
                allowed = student.user_id == request.user.id
            elif role == PARENT:
                parent = getattr(request.user, "parent_record", None)
                allowed = parent is not None and student.parent_id == parent.id
            elif role == TEACHER:
                record = getattr(request.user, "teacher_record", None)
                allowed = bool(record) and (
                    student.school_class.class_teacher_id == record.id
                    or student.school_class.class_subjects.filter(
                        teacher=record).exists())
        elif teacher is not None and not allowed:
            allowed = teacher.user_id == request.user.id
        elif student is None and teacher is None:
            allowed = False
        if not allowed:
            raise Http404("File not found.")

    content_type = mimetypes.guess_type(clean)[0] or "application/octet-stream"
    response = FileResponse(default_storage.open(clean, "rb"),
                            content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
