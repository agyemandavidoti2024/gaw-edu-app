from django.contrib import admin

from .models import ClassSubject, Enrollment, SchoolClass, Subject

admin.site.register(SchoolClass)
admin.site.register(Subject)
admin.site.register(ClassSubject)
admin.site.register(Enrollment)
