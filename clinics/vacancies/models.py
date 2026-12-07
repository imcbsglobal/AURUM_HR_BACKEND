"""Vacancy records owned by the clinics app."""
from django.db import models


class Vacancy(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'Draft', 'Draft'
        PUBLISHED = 'Published', 'Published'
        CLOSED = 'Closed', 'Closed'

    class EmploymentType(models.TextChoices):
        FULL_TIME = 'Full-time', 'Full-time'
        PART_TIME = 'Part-time', 'Part-time'
        CONTRACT = 'Contract', 'Contract'
        INTERNSHIP = 'Internship', 'Internship'

    clinic = models.ForeignKey(
        'clinics.ClinicProfile', on_delete=models.CASCADE, related_name='vacancies'
    )
    title = models.CharField(max_length=140)
    specialty = models.CharField(max_length=80)
    city = models.CharField(max_length=80)
    employment_type = models.CharField(
        max_length=20, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    experience_years = models.PositiveSmallIntegerField(default=0)
    salary = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    expiry_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'clinics'
        ordering = ['-created_at']
        db_table = 'clinics_vacancy'

    def __str__(self):
        return self.title
