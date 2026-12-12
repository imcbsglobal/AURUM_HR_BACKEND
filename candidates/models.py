"""Candidate profiles owned by the candidates app."""
from django.conf import settings
from django.db import models


class CandidateProfile(models.Model):
    class Verification(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        VERIFIED = 'Verified', 'Verified'
        REJECTED = 'Rejected', 'Rejected'

    class Verification(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        VERIFIED = 'Verified', 'Verified'
        REJECTED = 'Rejected', 'Rejected'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='candidate_profile'
    )
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=24, blank=True)
    specialty = models.CharField(max_length=80, blank=True)
    registration_number = models.CharField(max_length=60, blank=True)
    experience_years = models.PositiveSmallIntegerField(default=0)
    education = models.TextField(blank=True)
    skills = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    summary = models.TextField(blank=True)
    resume = models.FileField(upload_to='resumes/', blank=True)
    resume_name = models.CharField(max_length=200, blank=True)
    resume_uploaded_at = models.DateTimeField(blank=True, null=True)
    resume_suggestions = models.JSONField(default=dict, blank=True)
    details_confirmed = models.BooleanField(default=False)
    operations_managed = models.BooleanField(
        default=False,
        help_text='Created manually by AURUM operations and editable from the operations console.',
    )
    is_verified = models.BooleanField(default=False)
    verification_status = models.CharField(
        max_length=10, choices=Verification.choices, default=Verification.PENDING
    )
    verification_status = models.CharField(
        max_length=10, choices=Verification.choices, default=Verification.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']
        db_table = 'accounts_candidateprofile'

    def __str__(self):
        return self.full_name


class SavedJob(models.Model):
    """A vacancy bookmarked by a candidate for later review."""
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_jobs'
    )
    vacancy = models.ForeignKey(
        'clinics.Vacancy', on_delete=models.CASCADE, related_name='saved_by_candidates'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['candidate', 'vacancy'], name='unique_candidate_saved_job'),
        ]

    def __str__(self):
        return f'{self.candidate_id}:{self.vacancy_id}'
