import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from applications.models import Application
from candidates.models import CandidateProfile
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

User = get_user_model()

VACANCY = {
    'title': 'General Dentist',
    'specialty': 'General dentistry',
    'city': 'Kochi',
    'employment_type': 'Full-time',
    'experience_years': 2,
    'salary': '₹5–7 LPA',
    'description': 'Provide general dental care.',
    'status': 'Published',
}


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class ApplicationApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.operations = User.objects.create_superuser(
            username='ops', email='ops@aurumhr.in', password='pass-12345'
        )
        self.clinic_user = User.objects.create_user(
            username='smile', email='work@smile.in', password='pass-12345',
            role=User.Role.CLINIC,
        )
        self.clinic = ClinicProfile.objects.create(
            user=self.clinic_user, clinic_name='Smile Dental', city='Kochi'
        )
        self.other_clinic_user = User.objects.create_user(
            username='bright', email='bright@example.com', password='pass-12345',
            role=User.Role.CLINIC,
        )
        self.other_clinic = ClinicProfile.objects.create(
            user=self.other_clinic_user, clinic_name='Bright Care', city='Kollam'
        )
        self.candidate_user = User.objects.create_user(
            username='anjali', email='anjali@example.com', password='pass-12345',
            role=User.Role.CANDIDATE,
        )
        self.profile = CandidateProfile.objects.create(
            user=self.candidate_user,
            full_name='Anjali Nair',
            phone='9876543210',
            specialty='General dentistry',
            registration_number='KDC/123',
            experience_years=3,
            education='BDS',
            skills='Restorative dentistry',
            location='Kochi',
            summary='Clinical dentist',
            details_confirmed=True,
            is_verified=True,
        )
        self.profile.resume.save('anjali-cv.txt', ContentFile(b'ANJALI CV'), save=True)
        self.vacancy = Vacancy.objects.create(clinic=self.clinic, **VACANCY)

    def authenticate(self, user):
        self.client.force_authenticate(user)

    def test_candidate_applies_with_profile_and_cv_snapshot(self):
        self.authenticate(self.candidate_user)
        response = self.client.post(f'/api/vacancies/{self.vacancy.id}/apply/')
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['full_name'], 'Anjali Nair')
        self.assertEqual(body['clinic'], 'Smile Dental')
        self.assertEqual(body['cv_name'], 'anjali-cv.txt')
        self.assertTrue(body['cv_url'])

        application = Application.objects.get(pk=body['id'])
        self.profile.full_name = 'Changed Name'
        self.profile.save()
        self.assertEqual(application.full_name, 'Anjali Nair')

    def test_public_candidate_can_apply_without_account(self):
        self.clinic.is_verified = True
        self.clinic.qr_enabled = True
        self.clinic.save(update_fields=['is_verified', 'qr_enabled'])
        response = self.client.post(
            f'/api/public/vacancy/{self.vacancy.id}/apply/',
            {
                'full_name': 'Public Candidate',
                'email': 'public@example.com',
                'phone': '9876543210',
                'specialty': 'Orthodontics',
                'experience_years': '4',
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        application = Application.objects.get(pk=response.json()['application_id'])
        self.assertIsNone(application.candidate)
        self.assertEqual(application.full_name, 'Public Candidate')

    def test_duplicate_application_is_not_created(self):
        self.authenticate(self.candidate_user)
        self.client.post(f'/api/vacancies/{self.vacancy.id}/apply/')
        response = self.client.post(f'/api/vacancies/{self.vacancy.id}/apply/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['already_applied'])
        self.assertEqual(Application.objects.count(), 1)

    def test_candidate_cannot_apply_to_draft_vacancy(self):
        draft = Vacancy.objects.create(
            clinic=self.clinic, **{**VACANCY, 'title': 'Draft role', 'status': 'Draft'}
        )
        self.authenticate(self.candidate_user)
        response = self.client.post(f'/api/vacancies/{draft.id}/apply/')
        self.assertEqual(response.status_code, 404)

    def test_unverified_candidate_cannot_apply(self):
        self.profile.is_verified = False
        self.profile.save(update_fields=['is_verified'])
        self.authenticate(self.candidate_user)
        response = self.client.post(f'/api/vacancies/{self.vacancy.id}/apply/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'candidate_not_verified')

    def test_operations_can_list_and_share_applications(self):
        self.authenticate(self.candidate_user)
        self.client.post(f'/api/vacancies/{self.vacancy.id}/apply/')
        application = Application.objects.get()

        self.authenticate(self.operations)
        listed = self.client.get('/api/operations/applications/')
        self.assertEqual(len(listed.json()['applications']), 1)

        shared = self.client.post(f'/api/operations/applications/{application.id}/share/')
        self.assertEqual(shared.status_code, 200, shared.content)
        self.assertEqual(shared.json()['status'], 'Shared')
        application.refresh_from_db()
        self.assertEqual(application.shared_by, self.operations)
        self.assertIsNotNone(application.shared_at)

    def test_clinic_sees_only_shared_applications_for_own_vacancies(self):
        application = Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.candidate_user,
            clinic=self.clinic,
            full_name='Anjali Nair',
            email=self.candidate_user.email,
            status=Application.Status.SHARED,
        )
        Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.operations,
            clinic=self.clinic,
            full_name='Pending User',
            email=self.operations.email,
        )

        self.authenticate(self.clinic_user)
        response = self.client.get('/api/clinic/applications/')
        self.assertEqual(len(response.json()['applications']), 1)
        self.assertEqual(response.json()['applications'][0]['id'], application.id)

        self.authenticate(self.other_clinic_user)
        self.assertEqual(self.client.get('/api/clinic/applications/').json()['applications'], [])

    def test_role_guards(self):
        self.authenticate(self.candidate_user)
        self.assertEqual(self.client.get('/api/clinic/applications/').status_code, 403)
        self.assertEqual(self.client.get('/api/operations/applications/').status_code, 403)

        self.authenticate(self.clinic_user)
        self.assertEqual(self.client.get('/api/operations/applications/').status_code, 403)

    def test_clinic_can_schedule_interview_and_set_selection(self):
        application = Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.candidate_user,
            clinic=self.clinic,
            full_name='Anjali Nair',
            email=self.candidate_user.email,
            status=Application.Status.SHARED,
        )
        self.authenticate(self.clinic_user)
        response = self.client.patch(
            f'/api/clinic/applications/{application.id}/',
            {
                'interview_date': '2026-12-10',
                'interview_time': '14:30',
                'interview_note': 'Bring the original certificates.',
                'selection_status': 'Selected',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['scheduled'])
        self.assertEqual(body['interview_date'], '2026-12-10')
        self.assertEqual(body['interview_time'], '14:30')
        self.assertEqual(body['selection_status'], 'Selected')

        application.refresh_from_db()
        self.assertEqual(str(application.interview_date), '2026-12-10')
        self.assertEqual(application.interview_time.strftime('%H:%M'), '14:30')
        self.assertIsNotNone(application.interview_scheduled_at)

        scheduled = self.client.get('/api/clinic/applications/?scheduled=true')
        self.assertEqual(len(scheduled.json()['applications']), 1)
        selected = self.client.get('/api/clinic/applications/?selection=Selected')
        self.assertEqual(len(selected.json()['applications']), 1)
        not_selected = self.client.get('/api/clinic/applications/?selection=Not%20selected')
        self.assertEqual(not_selected.json()['applications'], [])

    def test_clinic_cannot_schedule_for_another_clinic(self):
        application = Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.candidate_user,
            clinic=self.clinic,
            full_name='Anjali Nair',
            email=self.candidate_user.email,
            status=Application.Status.SHARED,
        )
        self.authenticate(self.other_clinic_user)
        response = self.client.patch(
            f'/api/clinic/applications/{application.id}/',
            {'interview_date': '2026-12-10', 'interview_time': '14:30'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_interview_values_are_rejected(self):
        application = Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.candidate_user,
            clinic=self.clinic,
            full_name='Anjali Nair',
            email=self.candidate_user.email,
            status=Application.Status.SHARED,
        )
        self.authenticate(self.clinic_user)
        response = self.client.patch(
            f'/api/clinic/applications/{application.id}/',
            {'interview_date': '10-12-2026', 'interview_time': '14:30'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_interview_date')

    def test_candidate_sees_scheduled_interview_invitation(self):
        application = Application.objects.create(
            vacancy=self.vacancy,
            candidate=self.candidate_user,
            clinic=self.clinic,
            full_name='Anjali Nair',
            email=self.candidate_user.email,
            status=Application.Status.SHARED,
        )
        self.authenticate(self.clinic_user)
        scheduled = self.client.patch(
            f'/api/clinic/applications/{application.id}/',
            {
                'interview_date': '2026-12-10',
                'interview_time': '14:30',
                'interview_note': 'Report at the front desk.',
            },
            format='json',
        )
        self.assertEqual(scheduled.status_code, 200, scheduled.content)

        self.authenticate(self.candidate_user)
        invites = self.client.get('/api/applications/mine/?scheduled=true')
        self.assertEqual(len(invites.json()['applications']), 1)
        body = invites.json()['applications'][0]
        self.assertTrue(body['scheduled'])
        self.assertEqual(body['interview_date'], '2026-12-10')
        self.assertEqual(body['interview_time'], '14:30')
        self.assertEqual(body['interview_note'], 'Report at the front desk.')

        unscheduled = self.client.get('/api/applications/mine/?scheduled=false')
        self.assertEqual(unscheduled.json()['applications'], [])
