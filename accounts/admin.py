from django.contrib import admin

from .models import ParentGuardian, Profile

admin.site.register(Profile)
admin.site.register(ParentGuardian)
