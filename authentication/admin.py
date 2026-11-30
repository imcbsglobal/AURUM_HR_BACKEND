"""Django admin registration for the shared user model."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ('username', 'email', 'display_name', 'role', 'email_verified',
                    'is_staff', 'is_active', 'date_joined')
    list_filter = ('role', 'is_staff', 'is_superuser', 'is_active', 'email_verified')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'google_sub')
    readonly_fields = ('google_sub', 'last_login', 'date_joined')

    fieldsets = DjangoUserAdmin.fieldsets + (
        ('AURUM network', {
            'fields': ('role', 'google_sub', 'avatar_url', 'email_verified'),
            'description': 'Clinics and candidates sign in with Google. '
                           'Operations accounts use username + password.',
        }),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ('AURUM network', {'fields': ('email', 'role')}),
    )
