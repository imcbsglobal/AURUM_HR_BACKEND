"""Candidate profile, resume and operations directory tests."""
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from candidates.models import CandidateProfile
from candidates.resume import parse_resume

User = get_user_model()

RESUME_TEXT = """
Anjali Menon
Kochi, Kerala
anjali@example.com | +91 9847012345

Summary
Dental surgeon with 6 years of experience in patient care.

Education
BDS, Government Dental College, Kochi

Experience
Dental surgeon, Smile Dental — 6 years experience

Registration: KDC/12345
Skills: Endodontics, Crowns, Patient care
"""


class ResumeParsingTests(TestCase):
    def test_main_details_are_suggested_from_resume(self):
        result = parse_resume(RESUME_TEXT)
        suggestions = result['suggestions']
        self.assertEqual(suggestions['full_name'], 'Anjali Menon')
        self.assertEqual(suggestions['email'], 'anjali@example.com')
        self.assertEqual(suggestions['phone'], '9847012345')
        self.assertEqual(suggestions['specialty'], 'Endodontics')
        self.assertEqual(suggestions['registration_number'], 'KDC/12345')
        self.assertEqual(suggestions['experience_years'], 6)
        self.assertIn('Kochi', suggestions['location'])
        self.assertIn('education', result['found'])

    def test_specialty_and_city_use_exact_dropdown_values(self):
        suggestions = parse_resume('Ravi Menon\nPediatric dentist from Cochin\n')['suggestions']
        self.assertEqual(suggestions['specialty'], 'Paediatric dentistry')
        self.assertEqual(suggestions['location'], 'Kochi')
        other = parse_resume('Ravi Menon\nImplantologist in Mumbai\n')['suggestions']
        self.assertEqual(other['specialty'], 'Other')
        self.assertEqual(other['location'], 'Mumbai')

    def test_spaced_phone_inline_sections_and_city_are_found(self):
        text = """
        Anjali Menon
        Mobile: +91 98470 12345
        City: Thrissur
        Professional Summary: Dental surgeon with 8 years of experience in patient care.
        Key Skills: Root canal, Crowns, Communication, Teamwork
        Education: BDS, Government Dental College, Thrissur
        """
        suggestions = parse_resume(text)['suggestions']
        self.assertEqual(suggestions['phone'], '9847012345')
        self.assertEqual(suggestions['location'], 'Thrissur')
        self.assertIn('Communication', suggestions['skills'])
        self.assertIn('8 years', suggestions['summary'])


class CandidateProfileApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='anjali', email='anjali@example.com', password='pass-12345',
            role=User.Role.CANDIDATE,
        )
        self.client.force_authenticate(self.user)

    def test_resume_upload_returns_suggestions_without_saving_details(self):
        uploaded = SimpleUploadedFile('resume.txt', RESUME_TEXT.encode(), content_type='text/plain')
        response = self.client.post('/api/profile/candidate/resume/', {'resume': uploaded}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['suggestions']['full_name'], 'Anjali Menon')
        self.assertEqual(body['profile']['resume_name'], 'resume.txt')
        self.assertFalse(body['profile']['details_confirmed'])
        profile = CandidateProfile.objects.get(user=self.user)
        self.assertEqual(profile.full_name, self.user.display_name)
        self.assertTrue(profile.resume.name)

    def test_saved_resume_can_be_rechecked(self):
        text = 'Anjali Menon\nMobile: +91 98470 12345\nCity: Kochi\nKey Skills: Communication\n'
        uploaded = SimpleUploadedFile('resume.txt', text.encode(), content_type='text/plain')
        self.client.post('/api/profile/candidate/resume/', {'resume': uploaded}, format='multipart')
        response = self.client.get('/api/profile/candidate/resume/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['suggestions']['phone'], '9847012345')
        self.assertEqual(response.json()['suggestions']['location'], 'Kochi')
        self.assertIn('Communication', response.json()['suggestions']['skills'])

    def test_profile_can_be_saved_and_edited(self):
        response = self.client.put(
            '/api/profile/candidate/',
            {
                'full_name': 'Anjali Menon', 'phone': '9847012345',
                'specialty': 'Endodontics', 'registration_number': 'KDC/12345',
                'experience_years': 6, 'education': 'BDS, Government Dental College',
                'skills': 'Endodontics, Crowns', 'location': 'Kochi',
                'summary': 'Dental surgeon.', 'details_confirmed': True,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['is_complete'])
        profile = CandidateProfile.objects.get(user=self.user)
        self.assertEqual(profile.skills, 'Endodontics, Crowns')
        self.assertTrue(profile.details_confirmed)

        response = self.client.put(
            '/api/profile/candidate/', {'skills': 'Orthodontics'}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.content)
        profile.refresh_from_db()
        self.assertEqual(profile.skills, 'Orthodontics')

    def test_custom_specialty_can_be_saved(self):
        response = self.client.put('/api/profile/candidate/', {
            'full_name': 'Anjali Menon',
            'specialty': 'Implantology',
            'details_confirmed': True,
        }, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        profile = CandidateProfile.objects.get(user=self.user)
        self.assertEqual(profile.specialty, 'Implantology')

    def test_clinic_cannot_use_candidate_profile(self):
        self.user.role = User.Role.CLINIC
        self.user.save(update_fields=['role'])
        self.assertEqual(self.client.get('/api/profile/candidate/').status_code, 403)


class OperationsCandidateDirectoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.operations = User.objects.create_superuser(
            username='suser', email='suser@aurumhr.in', password='Aurum@2026'
        )
        self.candidate = User.objects.create_user(
            username='anjali', email='anjali@example.com', password='pass-12345',
            role=User.Role.CANDIDATE,
        )
        self.profile = CandidateProfile.objects.create(
            user=self.candidate,
            full_name='Dr. Anjali Menon',
            phone='9847012345',
            specialty='Endodontics',
            registration_number='KDC 13207',
            experience_years=4,
            education='BDS, Government Dental College',
            skills='Endodontics, Crowns',
            location='Kochi',
            summary='Dental surgeon.',
            details_confirmed=True,
        )

    def test_operations_lists_registered_candidate_details(self):
        self.client.force_authenticate(self.operations)
        response = self.client.get('/api/operations/candidates/')
        self.assertEqual(response.status_code, 200, response.content)

        row = response.json()['candidates'][0]
        self.assertEqual(row['id'], self.candidate.id)
        self.assertEqual(row['name'], 'Dr. Anjali Menon')
        self.assertEqual(row['email'], 'anjali@example.com')
        self.assertEqual(row['specialty'], 'Endodontics')
        self.assertEqual(row['location'], 'Kochi')
        self.assertEqual(row['phone'], '9847012345')
        self.assertEqual(row['education'], 'BDS, Government Dental College')
        self.assertEqual(row['skills'], 'Endodontics, Crowns')
        self.assertEqual(row['status'], 'Pending')
        self.assertTrue(row['details_confirmed'])

    def test_candidate_cannot_use_operations_directory(self):
        self.client.force_authenticate(self.candidate)
        response = self.client.get('/api/operations/candidates/')
        self.assertEqual(response.status_code, 403)

    def test_operations_requires_candidate_name_when_creating_account(self):
        self.client.force_authenticate(self.operations)
        response = self.client.post(
            '/api/operations/candidates/',
            {
                'email': 'new@example.com',
                'password': 'temporary-pass',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['field'], 'full_name')
