"""Remove all clinic/candidate data while preserving superuser accounts."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aurumhr.settings")

import django

django.setup()

from django.contrib.sessions.models import Session
from django.db import transaction
from rest_framework.authtoken.models import Token

from applications.models import Application
from authentication.models import User
from candidates.models import CandidateProfile
from clinics.models import ClinicDocument, ClinicProfile
from clinics.vacancies.models import Vacancy


def main():
    superuser_count = User.objects.filter(is_superuser=True).count()
    if not superuser_count:
        raise RuntimeError("Aborted: no superuser exists.")

    target_users = User.objects.filter(
        is_superuser=False,
        role__in=[User.Role.CANDIDATE, User.Role.CLINIC],
    )
    target_user_ids = list(target_users.values_list("id", flat=True))
    before = {
        "candidate_users": target_users.filter(role=User.Role.CANDIDATE).count(),
        "clinic_users": target_users.filter(role=User.Role.CLINIC).count(),
        "clinics": ClinicProfile.objects.count(),
        "candidates": CandidateProfile.objects.count(),
        "documents": ClinicDocument.objects.count(),
        "vacancies": Vacancy.objects.count(),
        "applications": Application.objects.count(),
        "tokens": Token.objects.filter(user_id__in=target_user_ids).count(),
    }

    with transaction.atomic():
        for document in ClinicDocument.objects.all():
            if document.file:
                document.file.delete(save=False)
        for profile in CandidateProfile.objects.all():
            if profile.resume:
                profile.resume.delete(save=False)
        for application in Application.objects.all():
            if application.cv_file:
                application.cv_file.delete(save=False)

        Application.objects.all().delete()
        ClinicDocument.objects.all().delete()
        CandidateProfile.objects.all().delete()
        ClinicProfile.objects.all().delete()
        Token.objects.filter(user_id__in=target_user_ids).delete()
        target_users.delete()

    print({
        "deleted": before,
        "remaining": {
            "users": User.objects.count(),
            "superusers": User.objects.filter(is_superuser=True).count(),
            "clinics": ClinicProfile.objects.count(),
            "candidates": CandidateProfile.objects.count(),
            "documents": ClinicDocument.objects.count(),
            "vacancies": Vacancy.objects.count(),
            "applications": Application.objects.count(),
            "tokens": Token.objects.count(),
            "sessions": Session.objects.count(),
        },
    })


if __name__ == "__main__":
    main()
