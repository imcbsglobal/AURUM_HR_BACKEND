#!/usr/bin/env python
"""
Seed the clinic sajiththomas236@gmail.com with ~20 job openings.

Idempotent: creates the clinic user + profile if missing, and only seeds
vacancies when that clinic has none.

Run: python seed_clinic_vacancies.py
"""

import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aurumhr.settings")
django.setup()

from authentication.models import User  # noqa: E402
from clinics.models import ClinicProfile  # noqa: E402
from clinics.vacancies.models import Vacancy  # noqa: E402

CLINIC_EMAIL = "sajiththomas236@gmail.com"
CLINIC_NAME = "Sajith Dental Clinic"
CONTACT_NAME = "Sajith Thomas"
PHONE = "+91 9847012345"
CITY = "Kochi"
DEFAULT_PASSWORD = "Clinic@12345"

VACANCIES = [
    ("General Dentist", "General dentistry", "Full-time", 2, "₹3,00,000 - ₹4,50,000"),
    ("Orthodontist", "Orthodontics", "Full-time", 4, "₹6,00,000 - ₹9,00,000"),
    ("Endodontist", "Endodontics", "Full-time", 3, "₹5,50,000 - ₹7,50,000"),
    ("Periodontist", "Periodontics", "Full-time", 3, "₹5,50,000 - ₹8,00,000"),
    ("Prosthodontist", "Prosthodontics", "Contract", 5, "₹7,00,000 - ₹10,00,000"),
    ("Paediatric Dentist", "Paediatric dentistry", "Part-time", 2, "₹2,40,000 - ₹3,60,000"),
    ("Oral & Maxillofacial Surgeon", "Oral & maxillofacial surgery", "Full-time", 6, "₹9,00,000 - ₹14,00,000"),
    ("Dental Hygienist", "General dentistry", "Full-time", 1, "₹1,80,000 - ₹2,40,000"),
    ("Dental Assistant", "General dentistry", "Full-time", 0, "₹1,20,000 - ₹1,80,000"),
    ("Front Office Coordinator", "Other", "Full-time", 1, "₹1,80,000 - ₹2,40,000"),
    ("Implantologist", "Prosthodontics", "Contract", 5, "₹8,00,000 - ₹12,00,000"),
    ("Cosmetic Dentist", "Prosthodontics", "Part-time", 3, "₹3,00,000 - ₹4,80,000"),
    ("Laser Dentistry Specialist", "Other", "Contract", 4, "₹6,00,000 - ₹8,40,000"),
    ("Dental Lab Technician", "Prosthodontics", "Full-time", 2, "₹2,40,000 - ₹3,60,000"),
    ("Dental Radiographer", "Other", "Part-time", 1, "₹1,80,000 - ₹2,40,000"),
    ("Community Dentist", "General dentistry", "Contract", 2, "₹3,00,000 - ₹4,20,000"),
    ("Dental Receptionist", "Other", "Part-time", 0, "₹1,20,000 - ₹1,80,000"),
    ("Associate Dentist", "General dentistry", "Full-time", 2, "₹3,60,000 - ₹5,40,000"),
    ("Senior Consultant", "Oral & maxillofacial surgery", "Full-time", 8, "₹12,00,000 - ₹18,00,000"),
    ("Dental Trainee / Intern", "General dentistry", "Internship", 0, "₹60,000 - ₹1,20,000"),
]


def main() -> None:
    user = User.objects.filter(email__iexact=CLINIC_EMAIL).first()
    created_user = False
    if user is None:
        user = User.objects.create_user(
            username=CLINIC_EMAIL.split("@")[0],
            email=CLINIC_EMAIL,
            password=DEFAULT_PASSWORD,
            role=User.Role.CLINIC,
            first_name=CONTACT_NAME.split(" ")[0],
            last_name=CONTACT_NAME.split(" ", 1)[-1],
            email_verified=True,
        )
        created_user = True
        print(f"Created clinic user '{user.username}' (password: {DEFAULT_PASSWORD})")
    else:
        print(f"Clinic user already exists: {user.username}")

    profile, _ = ClinicProfile.objects.get_or_create(
        user=user,
        defaults={
            "clinic_name": CLINIC_NAME,
            "contact_name": CONTACT_NAME,
            "phone": PHONE,
            "city": CITY,
            "verification_status": ClinicProfile.Verification.VERIFIED,
            "is_verified": True,
        },
    )

    existing = Vacancy.objects.filter(clinic=profile).count()
    if existing:
        print(f"Clinic already has {existing} vacancy(ies); skipping seed.")
        return

    for title, specialty, emp_type, exp, salary in VACANCIES:
        Vacancy.objects.create(
            clinic=profile,
            title=title,
            specialty=specialty,
            city=CITY,
            employment_type=emp_type,
            experience_years=exp,
            salary=salary,
            description=(
                f"{CLINIC_NAME} is looking for a {title} to join our team in {CITY}. "
                "Bring your clinical skills to a patient-first practice with modern equipment."
            ),
            status=Vacancy.Status.PUBLISHED,
        )

    total = Vacancy.objects.filter(clinic=profile).count()
    print(f"Seeded {len(VACANCIES)} vacancies. Clinic now has {total} published openings.")


if __name__ == "__main__":
    main()