"""Create 20 distinct draft openings for the exact IMCB Solutions LLP clinic."""

import os
from datetime import timedelta

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'aurumhr.settings')
django.setup()

from django.utils import timezone  # noqa: E402
from clinics.models import ClinicProfile  # noqa: E402
from clinics.vacancies.models import Vacancy  # noqa: E402


OPENINGS = [
    ('General Dentist', 'General dentistry', 'Full-time', 2, 'Patient-focused general dentistry across routine and preventive care.'),
    ('Senior General Dentist', 'General dentistry', 'Full-time', 5, 'Lead comprehensive treatment planning and mentor the clinical team.'),
    ('Orthodontist', 'Orthodontics', 'Full-time', 3, 'Plan and deliver fixed, removable, and clear-aligner orthodontic treatments.'),
    ('Associate Orthodontist', 'Orthodontics', 'Part-time', 2, 'Support orthodontic consultations, reviews, and treatment adjustments.'),
    ('Endodontist', 'Endodontics', 'Full-time', 3, 'Provide microscope-assisted root canal therapy and complex endodontic care.'),
    ('Periodontist', 'Periodontics', 'Contract', 4, 'Manage periodontal diagnosis, non-surgical therapy, and supportive maintenance.'),
    ('Prosthodontist', 'Prosthodontics', 'Full-time', 5, 'Deliver restorative and prosthodontic solutions for complex patient cases.'),
    ('Paediatric Dentist', 'Paediatric dentistry', 'Part-time', 2, 'Create positive dental experiences while providing preventive care for children.'),
    ('Oral Surgeon', 'Oral & maxillofacial surgery', 'Contract', 6, 'Handle minor oral surgery, extractions, and surgical treatment planning.'),
    ('Implant Dentist', 'Implantology', 'Full-time', 4, 'Plan implant cases and coordinate surgical and restorative treatment stages.'),
    ('Cosmetic Dentist', 'Cosmetic dentistry', 'Part-time', 3, 'Design ethical cosmetic treatment plans focused on natural-looking outcomes.'),
    ('Laser Dentistry Specialist', 'Laser dentistry', 'Contract', 3, 'Use modern laser protocols for soft-tissue and minimally invasive procedures.'),
    ('Dental Hygienist', 'General dentistry', 'Full-time', 1, 'Deliver scaling, polishing, oral hygiene education, and preventive reviews.'),
    ('Dental Assistant', 'General dentistry', 'Full-time', 0, 'Support chairside procedures, room preparation, sterilisation, and patient care.'),
    ('Senior Dental Assistant', 'General dentistry', 'Full-time', 3, 'Coordinate chairside assistance and help maintain efficient clinical workflows.'),
    ('Dental Radiographer', 'Dental radiology', 'Part-time', 1, 'Capture high-quality dental imaging while following safety and documentation protocols.'),
    ('Dental Lab Coordinator', 'Prosthodontics', 'Full-time', 2, 'Coordinate laboratory cases, shade records, timelines, and clinician communication.'),
    ('Patient Care Coordinator', 'Practice operations', 'Full-time', 2, 'Guide patients through appointments, treatment plans, follow-ups, and care journeys.'),
    ('Front Office Executive', 'Practice operations', 'Full-time', 1, 'Manage reception, scheduling, patient enquiries, and smooth daily front-desk operations.'),
    ('Dental Intern', 'General dentistry', 'Internship', 0, 'Gain supervised exposure to clinical workflows, preventive care, and patient communication.'),
]


def main():
    clinic = ClinicProfile.objects.get(clinic_name='IMCB Solutions LLP')
    expiry = timezone.localdate() + timedelta(days=365)
    created = 0
    city = clinic.city or 'Kerala'
    for title, specialty, employment_type, experience_years, description in OPENINGS:
        _, was_created = Vacancy.objects.get_or_create(
            clinic=clinic,
            title=title,
            defaults={
                'specialty': specialty,
                'city': city,
                'employment_type': employment_type,
                'experience_years': experience_years,
                'salary': 'Competitive salary',
                'description': description,
                'status': Vacancy.Status.DRAFT,
                'expiry_date': expiry,
            },
        )
        created += int(was_created)
    print(f'Created {created} openings for {clinic.clinic_name}; total: {clinic.vacancies.count()}')


if __name__ == '__main__':
    main()
