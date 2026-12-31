from django.contrib import admin

from .models import Examination, GradeRule, Result

admin.site.register(Examination)
admin.site.register(GradeRule)
admin.site.register(Result)
