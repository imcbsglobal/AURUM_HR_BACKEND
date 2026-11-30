"""Django admin registration for candidate profiles."""
from django.contrib import admin

from .models import CandidateProfile


@admin.register(CandidateProfile)
class CandidateProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'specialty', 'experience_years', 'phone', 'is_verified', 'created_at')
    list_filter = ('is_verified', 'specialty')
    list_editable = ('is_verified',)
    search_fields = ('full_name', 'user__email', 'user__username', 'registration_number')
