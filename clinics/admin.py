"""Django admin registration for clinic profiles."""
from django.contrib import admin

from .models import ClinicProfile, Vacancy


@admin.register(ClinicProfile)
class ClinicProfileAdmin(admin.ModelAdmin):
    list_display = ('clinic_name', 'user', 'city', 'phone', 'verification_status', 'is_verified', 'created_at')
    list_filter = ('verification_status', 'is_verified', 'city')
    list_editable = ('verification_status', 'is_verified')
    search_fields = ('clinic_name', 'contact_name', 'user__email', 'user__username')


@admin.register(Vacancy)
class VacancyAdmin(admin.ModelAdmin):
    list_display = ('title', 'clinic', 'city', 'employment_type', 'status', 'created_at')
    list_filter = ('status', 'employment_type', 'city')
    list_editable = ('status',)
    search_fields = ('title', 'specialty', 'city', 'clinic__clinic_name')
