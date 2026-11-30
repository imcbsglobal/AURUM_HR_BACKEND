"""Create or reset the AURUM operations superuser used by the console.

    python manage.py ensure_suser
    AURUM_SUSER_PASSWORD=... python manage.py ensure_suser
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()

DEFAULT_PASSWORD = 'Aurum@2026'


class Command(BaseCommand):
    help = 'Create or reset the `suser` operations superuser.'

    def add_arguments(self, parser):
        parser.add_argument('--password', help='Override AURUM_SUSER_PASSWORD.')

    def handle(self, *args, **options):
        password = options['password'] or os.environ.get('AURUM_SUSER_PASSWORD', DEFAULT_PASSWORD)
        user, created = User.objects.get_or_create(
            username='suser',
            defaults={
                'email': 'suser@aurumhr.in',
                'role': User.Role.OPERATIONS,
                'is_staff': True,
                'is_superuser': True,
                'email_verified': True,
            },
        )
        user.role = User.Role.OPERATIONS
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        action = 'Created' if created else 'Updated'
        self.stdout.write(self.style.SUCCESS(f'{action} operations superuser `suser`.'))
