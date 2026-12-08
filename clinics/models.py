"""Clinic profiles owned by the clinics app."""
from django.conf import settings
from django.db import models


class ClinicProfile(models.Model):
    class Verification(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        VERIFIED = 'Verified', 'Verified'
        REJECTED = 'Rejected', 'Rejected'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='clinic_profile'
    )
    clinic_name = models.CharField(max_length=140)
    contact_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=24, blank=True)
    address = models.CharField(max_length=240, blank=True)
    city = models.CharField(max_length=80, blank=True)
    licence_number = models.CharField(max_length=60, blank=True)
    verification_status = models.CharField(
        max_length=10, choices=Verification.choices, default=Verification.PENDING
    )
    rejection_reason = models.TextField(blank=True)
    is_verified = models.BooleanField(default=False)
    qr_enabled = models.BooleanField(default=True)
    operations_managed = models.BooleanField(
        default=False,
        help_text='Created manually by AURUM operations and editable from the operations console.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['clinic_name']
        db_table = 'accounts_clinicprofile'

    def __str__(self):
        return self.clinic_name


class ClinicDocument(models.Model):
    clinic = models.ForeignKey(ClinicProfile, on_delete=models.CASCADE, related_name='documents')
    file = models.FileField(upload_to='clinics/documents/')
    original_name = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.original_name


from .vacancies.models import Vacancy
