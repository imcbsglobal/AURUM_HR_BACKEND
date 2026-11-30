"""Vacancy API tests."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

User = get_user_model()

VACANCY = {
    'title': 'Orthodontist',
    'specialty': 'Orthodontics',
    'city': 'Kochi',
    'employment_type': 'Full-time',
    'experience_years': 3,
    'salary': '₹6–9 LPA',
    'description': 'Manage orthodontic cases and mentoring.',
    'status': 'Draft',
}


class VacancyApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.operations = User.objects.create_superuser(
            username='suser', email='suser@aurumhr.in', password='Aurum@2026'
        )
        self.clinic_user = User.objects.create_user(
            username='smile', email='work@smile.in', password='pass-12345',
            role=User.Role.CLINIC,
        )
        self.clinic = ClinicProfile.objects.create(
            user=self.clinic_user, clinic_name='Smile Dental', city='Kochi'
        )
        self.candidate = User.objects.create_user(
            username='anjali', email='anjali@example.com', password='pass-12345',
            role=User.Role.CANDIDATE,
        )

    def test_clinic_can_create_and_list_own_vacancies(self):
        self.client.force_authenticate(self.clinic_user)
        response = self.client.post('/api/clinic/vacancies/', VACANCY, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['clinic'], 'Smile Dental')

        listed = self.client.get('/api/clinic/vacancies/')
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual(len(listed.json()['vacancies']), 1)

    def test_clinic_can_publish_and_candidate_sees_only_published(self):
        vacancy = Vacancy.objects.create(clinic=self.clinic, **VACANCY)
        self.client.force_authenticate(self.clinic_user)
        response = self.client.put(
            f'/api/clinic/vacancies/{vacancy.id}/', {**VACANCY, 'status': 'Published'}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], 'Published')

        self.client.force_authenticate(self.candidate)
        listed = self.client.get('/api/vacancies/')
        self.assertEqual(len(listed.json()['vacancies']), 1)
        self.assertEqual(listed.json()['vacancies'][0]['title'], 'Orthodontist')

        draft = Vacancy.objects.create(clinic=self.clinic, **{**VACANCY, 'title': 'Draft role'})
        self.assertEqual(len(self.client.get('/api/vacancies/').json()['vacancies']), 1)
        self.assertIsNotNone(draft)

    def test_clinic_can_delete_own_vacancy(self):
        vacancy = Vacancy.objects.create(clinic=self.clinic, **VACANCY)
        self.client.force_authenticate(self.clinic_user)
        response = self.client.delete(f'/api/clinic/vacancies/{vacancy.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Vacancy.objects.filter(pk=vacancy.id).exists())

    def test_another_clinic_cannot_edit(self):
        vacancy = Vacancy.objects.create(clinic=self.clinic, **VACANCY)
        other_user = User.objects.create_user(
            username='bright', email='bright@example.com', password='pass-12345',
            role=User.Role.CLINIC,
        )
        ClinicProfile.objects.create(user=other_user, clinic_name='Bright Care', city='Kochi')
        self.client.force_authenticate(other_user)
        response = self.client.put(
            f'/api/clinic/vacancies/{vacancy.id}/', VACANCY, format='json'
        )
        self.assertEqual(response.status_code, 403)

    def test_operations_can_list_all_vacancies(self):
        Vacancy.objects.create(clinic=self.clinic, **VACANCY)
        self.client.force_authenticate(self.operations)
        response = self.client.get('/api/operations/vacancies/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()['vacancies']), 1)

    def test_clinic_cannot_use_candidate_vacancy_list(self):
        self.client.force_authenticate(self.clinic_user)
        self.assertEqual(self.client.get('/api/vacancies/').status_code, 403)
