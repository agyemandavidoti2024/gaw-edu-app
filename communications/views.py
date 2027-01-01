from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Profile
from core.models import log_audit
from core.pagination import paginate
from core.permissions import ADMIN, SCHOOL_ADMIN, PARENT, STUDENT, TEACHER, management_required, get_role

from .forms import AnnouncementForm
from .models import Announcement, Notification

AUDIENCE_ROLES = {
    Announcement.Audience.TEACHERS: [Profile.Role.TEACHER],
    Announcement.Audience.STUDENTS: [Profile.Role.STUDENT],
    Announcement.Audience.PARENTS: [Profile.Role.PARENT],
    Announcement.Audience.ALL: [
        Profile.Role.TEACHER, Profile.Role.STUDENT, Profile.Role.PARENT,
    ],
}


@login_required
def announcement_list(request):
    role = get_role(request.user)
    # Management sees drafts/unpublished too, so they can edit or
    # unpublish; everyone else sees published only.
    announcements = (Announcement.objects.all()
                     if role in (ADMIN, SCHOOL_ADMIN)
                     else Announcement.objects.filter(is_published=True))
    if role == TEACHER:
        announcements = announcements.filter(audience__in=["ALL", "TEACHERS"])
    elif role == STUDENT:
        announcements = announcements.filter(audience__in=["ALL", "STUDENTS"])
    elif role == PARENT:
        announcements = announcements.filter(audience__in=["ALL", "PARENTS"])
    elif role not in (ADMIN, SCHOOL_ADMIN):
        announcements = announcements.filter(audience="ALL")
    return render(request, "communications/announcement_list.html", {
        "announcements": announcements,
        "is_admin": role in (ADMIN, SCHOOL_ADMIN),
    })


@management_required
def announcement_create(request):
    form = AnnouncementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        announcement = form.save(commit=False)
        announcement.author = request.user
        announcement.save()
        if announcement.is_published:
            roles = AUDIENCE_ROLES[announcement.audience]
            recipients = User.objects.filter(
                profile__role__in=roles, is_active=True)
            Notification.objects.bulk_create([
                Notification(
                    user=user, announcement=announcement,
                    title=announcement.title, message=announcement.body[:500],
                )
                for user in recipients
            ])
        log_audit(request.user, "announcement.create", announcement.title)
        messages.success(request, "Announcement published and notifications sent." if announcement.is_published else "Announcement saved as a draft. No notifications were sent.")
        return redirect("communications:announcements")
    return render(request, "shared/form.html", {
        "title": "Publish announcement", "form": form,
        "back_url": "communications:announcements"})


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(user=request.user)
    page, querystring = paginate(request, notifications)
    return render(request, "communications/notification_list.html",
                  {"notifications": page, "page_obj": page,
                   "querystring": querystring,
                   "unread_count": notifications.filter(is_read=False).count()})


@login_required
@require_POST
def notification_mark_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    return redirect("communications:notifications")


@login_required
@require_POST
def notifications_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("communications:notifications")


@management_required
def announcement_edit(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk)
    form = AnnouncementForm(request.POST or None, instance=announcement)
    was_published = announcement.is_published
    if request.method == "POST" and form.is_valid():
        announcement = form.save()
        sent = 0
        if announcement.is_published and not was_published:
            roles = AUDIENCE_ROLES[announcement.audience]
            recipients = User.objects.filter(profile__role__in=roles, is_active=True)
            notes = [Notification(user=user, announcement=announcement,
                     title=announcement.title, message=announcement.body[:500])
                     for user in recipients]
            Notification.objects.bulk_create(notes)
            sent = len(notes)
        log_audit(request.user, "announcement.update", announcement.title)
        messages.success(request, f"Announcement published and {sent} notification(s) sent." if sent or (announcement.is_published and not was_published) else "Announcement updated. Existing notifications were not resent.")
        return redirect("communications:announcements")
    return render(request, "shared/form.html", {
        "title": "Edit announcement", "form": form,
        "back_url": "communications:announcements"})


@management_required
@require_POST
def announcement_delete(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk)
    title = announcement.title
    announcement.delete()
    log_audit(request.user, "announcement.delete", title)
    messages.success(request, "Announcement deleted.")
    return redirect("communications:announcements")
