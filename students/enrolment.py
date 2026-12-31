"""Helpers for enrolling a student and creating their portal login.

Used by two presentation/demo paths:
1. Public admissions application -> administrator clicks "Enrol student".
2. Administrator registers a student directly and ticks "create login".

The temporary password is generated here, shown to the administrator
once, and never stored in plain text: Django hashes it when the user
account is created.
"""
import secrets
import string

from django.contrib.auth.models import User

from academics.models import Enrollment
from accounts.models import Profile
from core.models import AcademicYear


def generate_temporary_password(length=12):
    """A strong, readable temporary password, e.g. ``K7m-Q2x9-P4d8``."""
    alphabet = string.ascii_letters + string.digits
    groups = ["".join(secrets.choice(alphabet) for _ in range(4))
              for _ in range(length // 4)]
    return "-".join(groups)


def username_for_student(student):
    """Deterministic username from the admission number, collision-safe.

    ``STU-2026-0004`` becomes ``stu-2026-0004``. If that username is
    already taken, a numeric suffix is added (``stu-2026-0004-2``).
    """
    base = (student.student_id or f"student-{student.pk}").lower()
    username = base
    suffix = 2
    while User.objects.filter(username=username).exists():
        username = f"{base}-{suffix}"
        suffix += 1
    return username


def create_student_login(student):
    """Create the student's portal account. Returns (username, password).

    Returns ``None`` if the student already has a login, so calling
    this twice can never create a second account for one student.
    """
    if student.user_id:
        return None
    username = username_for_student(student)
    temporary_password = generate_temporary_password()
    user = User.objects.create_user(
        username=username,
        password=temporary_password,  # hashed by Django, never stored raw
        first_name=student.first_name,
        last_name=student.last_name,
        email=student.email or "",
    )
    Profile.objects.create(user=user, role=Profile.Role.STUDENT,
                           must_change_password=True)
    student.user = user
    student.save(update_fields=["user", "updated_at"])
    return username, temporary_password


def sync_enrollment(student):
    """Keep the current-year enrollment in the student's actual class."""
    year = AcademicYear.objects.filter(is_current=True).first()
    if year:
        Enrollment.objects.update_or_create(
            student=student, academic_year=year,
            defaults={"school_class": student.school_class,
                      "is_active": student.is_active},
        )


def split_full_name(full_name):
    """'Akosua Frimpong' -> ('Akosua', 'Frimpong'); one word is kept whole."""
    parts = (full_name or "").strip().split(None, 1)
    if not parts:
        return "", ""
    return parts[0], parts[1] if len(parts) > 1 else ""


def get_or_create_guardian(full_name, relationship="", phone="", email="",
                           mutate_existing=True):
    """Create a guardian from typed details.

    The applying/registering person always TYPES the parent/guardian
    name; there is never a dropdown of existing parents. An existing
    record is reused only when it is clearly the same person: same
    name and same phone, or same name and same email (for example a
    second child of the same guardian). Otherwise a new record is
    created, so one family's details never overwrite another's.
    """
    from accounts.models import ParentGuardian

    first, last = split_full_name(full_name)
    phone = (phone or "").strip()
    email = (email or "").strip()
    guardian = None
    if phone:
        guardian = ParentGuardian.objects.filter(
            first_name__iexact=first, last_name__iexact=last,
            phone=phone).first()
    if guardian is None and email:
        guardian = ParentGuardian.objects.filter(
            first_name__iexact=first, last_name__iexact=last,
            email__iexact=email).first()
    if guardian is None:
        guardian = ParentGuardian.objects.create(
            first_name=first, last_name=last,
            relationship=relationship or "", phone=phone, email=email)
        return guardian
    if not mutate_existing:
        # Unauthenticated application: reuse the record for linking
        # only. Never let a stranger rewrite a real guardian's
        # details; an administrator can correct them after review.
        return guardian
    changed = []
    if relationship and guardian.relationship != relationship:
        guardian.relationship = relationship
        changed.append("relationship")
    if email and not guardian.email:
        guardian.email = email
        changed.append("email")
    if phone and not guardian.phone:
        guardian.phone = phone
        changed.append("phone")
    if changed:
        guardian.save(update_fields=changed + ["updated_at"])
    return guardian


def notify_new_student(student, source="online application"):
    """Tell management and the class teacher a student was added.

    Creates an in-app Notification (shown in the portal bell/list)
    for every Super/School Administrator and for the teacher in
    charge of the student's class, so "New student added: <name>
    (<class>)" is visible without searching. Returns the number of
    notifications created. Never includes any password.
    """
    from django.contrib.auth.models import User
    from django.db.models import Q

    from communications.models import Notification

    recipients = User.objects.filter(is_active=True).filter(
        Q(is_superuser=True)
        | Q(profile__role__in=[Profile.Role.SUPER_ADMIN,
                               Profile.Role.SCHOOL_ADMIN])
    )
    recipient_ids = set(recipients.values_list("id", flat=True))
    class_teacher = getattr(student.school_class, "class_teacher", None)
    if class_teacher is not None and class_teacher.user_id:
        recipient_ids.add(class_teacher.user_id)
    # The new student never notifies themselves.
    recipient_ids.discard(student.user_id)
    title = f"New student added: {student.full_name} ({student.school_class})"
    guardian = student.parent.full_name if student.parent_id else ""
    message = (
        f"{student.full_name} ({student.student_id}) joined "
        f"{student.school_class} through {source}."
        + (f" Parent/guardian: {guardian}." if guardian else "")
        + " Open the student record or the application to review."
    )
    Notification.objects.bulk_create([
        Notification(user_id=user_id, title=title, message=message)
        for user_id in sorted(recipient_ids)
    ])
    return len(recipient_ids)
