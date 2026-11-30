from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'vacancy', 'clinic', 'status', 'shared_at', 'created_at')
    list_filter = ('status', 'specialty', 'clinic')
    search_fields = ('full_name', 'email', 'phone', 'vacancy__title', 'clinic__clinic_name')
