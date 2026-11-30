"""Clinic operations directory tests."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from clinics.models import ClinicProfile

User = get_user_model()


class OperationsClinicDirectoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.operations = User.objects.create_superuser(
            username='suser', email='suser@aurumhr.in', password='Aurum@2026'
        )
        self.clinic_user = User.objects.create_user(
            username='smile', email='work@smile.in', password='pass-12345',
            role=User.Role.CLINIC,
        )
        self.clinic_user.first_name = 'Ravi'
        self.clinic_user.last_name = 'Menon'
        self.clinic_user.save(update_fields=['first_name', 'last_name'])
        self.profile = ClinicProfile.objects.create(
            user=self.clinic_user,
            clinic_name='Smile Dental',
            contact_name='Dr. Ravi Menon',
            phone='9847012345',
            city='Kochi',
            licence_number='KDC/CL/221',
        )

    def test_operations_lists_registered_clinic_details(self):
        self.client.force_authenticate(self.operations)
        response = self.client.get('/api/operations/clinics/')
        self.assertEqual(response.status_code, 200, response.content)

        row = response.json()['clinics'][0]
        self.assertEqual(row['id'], self.clinic_user.id)
        self.assertEqual(row['name'], 'Smile Dental')
        self.assertEqual(row['email'], 'work@smile.in')
        self.assertEqual(row['contact'], 'Dr. Ravi Menon')
        self.assertEqual(row['phone'], '9847012345')
        self.assertEqual(row['city'], 'Kochi')
        self.assertEqual(row['licence'], 'KDC/CL/221')
        self.assertEqual(row['status'], 'Pending')

    def test_clinic_cannot_use_operations_directory(self):
        self.client.force_authenticate(self.clinic_user)
        response = self.client.get('/api/operations/clinics/')
        self.assertEqual(response.status_code, 403)
