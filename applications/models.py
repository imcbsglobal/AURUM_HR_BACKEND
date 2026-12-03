from django.conf import settings
from django.db import models


class Application(models.Model):
    class Status(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        SHARED = 'Shared', 'Shared'
        DECLINED = 'Declined', 'Declined'

    class Selection(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        SELECTED = 'Selected', 'Selected'
        NOT_SELECTED = 'Not selected', 'Not selected'

    vacancy = models.ForeignKey(
        'clinics.Vacancy', on_delete=models.CASCADE, related_name='applications'
    )
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='applications',
        null=True, blank=True,
    )
    clinic = models.ForeignKey(
        'clinics.ClinicProfile', on_delete=models.CASCADE, related_name='applications'
    )
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='shared_applications',
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)

    full_name = models.CharField(max_length=120)
    email = models.EmailField(max_length=180)
    phone = models.CharField(max_length=24, blank=True)
    specialty = models.CharField(max_length=80, blank=True)
    registration_number = models.CharField(max_length=60, blank=True)
    experience_years = models.PositiveSmallIntegerField(default=0)
    education = models.TextField(blank=True)
    skills = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    summary = models.TextField(blank=True)
    details_confirmed = models.BooleanField(default=False)

    cv_file = models.FileField(upload_to='applications/cv/', blank=True)
    cv_name = models.CharField(max_length=200, blank=True)
    cv_uploaded_at = models.DateTimeField(blank=True, null=True)
    shared_at = models.DateTimeField(blank=True, null=True)

    interview_date = models.DateField(blank=True, null=True)
    interview_time = models.TimeField(blank=True, null=True)
    interview_note = models.TextField(blank=True)
    interview_scheduled_at = models.DateTimeField(blank=True, null=True)
    selection_status = models.CharField(
        max_length=12, choices=Selection.choices, default=Selection.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        db_table = 'applications_application'
        constraints = [
            models.UniqueConstraint(
                fields=['vacancy', 'candidate'], name='unique_vacancy_candidate_application'
            )
        ]

    def __str__(self):
        return f'{self.full_name} — {self.vacancy.title}'
