from django.db import DatabaseError

from communications.models import Notification
from core.models import PublicEnquiry, SchoolProfile
from core.permissions import MANAGEMENT_ROLES, get_role


def school_context(request):
    try:
        profile = SchoolProfile.load()
    except DatabaseError:
        profile = SchoolProfile()
    unread = 0
    new_enquiries = 0
    role = get_role(request.user)
    if request.user.is_authenticated:
        unread = Notification.objects.filter(user=request.user, is_read=False).count()
        if role in MANAGEMENT_ROLES:
            new_enquiries = PublicEnquiry.objects.filter(
                status=PublicEnquiry.Status.NEW).count()
    role_labels = {
        "SUPER_ADMIN": "Super Administrator",
        "SCHOOL_ADMIN": "School Administrator",
        "TEACHER": "Teacher",
        "STUDENT": "Student",
        "PARENT": "Parent/Guardian",
    }
    return {
        "school_profile": profile,
        "school_name": profile.name,
        "platform_name": "G.A.W EDU APP",
        "current_role": role,
        "current_role_label": role_labels.get(role, ""),
        "is_management": role in MANAGEMENT_ROLES,
        "unread_notifications": unread,
        "new_enquiries": new_enquiries,
    }
