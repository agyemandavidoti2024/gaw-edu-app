"""Server-side role checks used by every restricted view."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from accounts.models import Profile

ADMIN = Profile.Role.SUPER_ADMIN
SCHOOL_ADMIN = Profile.Role.SCHOOL_ADMIN
TEACHER = Profile.Role.TEACHER
STUDENT = Profile.Role.STUDENT
PARENT = Profile.Role.PARENT
MANAGEMENT_ROLES = (ADMIN, SCHOOL_ADMIN)


def get_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return ADMIN
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


def is_management(user):
    return get_role(user) in MANAGEMENT_ROLES


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) not in roles:
                messages.error(request, "You do not have permission to access that page.")
                return redirect("core:dashboard")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


# Super Administrator only (system and school-profile settings).
admin_required = role_required(ADMIN)
super_admin_required = admin_required
# Day-to-day school operations: Super Administrator + School Administrator.
management_required = role_required(ADMIN, SCHOOL_ADMIN)
management_or_teacher = role_required(ADMIN, SCHOOL_ADMIN, TEACHER)
# Backwards-compatible alias used by older imports.
admin_or_teacher = management_or_teacher
