"""Auth surface tests."""
import base64
import json
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from authentication.google import GoogleAuthError, unverified_claims, verify_google_credential
from candidates.models import CandidateProfile
from clinics.models import ClinicProfile

User = get_user_model()

GOOGLE_PAYLOAD = {
    'sub': 'google-sub-123456',
    'email': 'anjali@example.com',
    'email_verified': True,
    'given_name': 'Anjali',
    'family_name': 'Menon',
    'picture': 'https://example.com/avatar.png',
    'name': 'Anjali Menon',
    'iss': 'accounts.google.com',
}


class HealthTests(TestCase):
    def test_health_reports_google_state(self):
        response = self.client.get('/api/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['service'], 'aurum-hr-api')
        self.assertIn('google', response.json())


@override_settings(GOOGLE_CLIENT_ID='')
class GoogleNotConfiguredTests(TestCase):
    def test_google_endpoint_is_off_without_client_id(self):
        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'x' * 40, 'role': 'candidate'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['code'], 'google_not_configured')


@override_settings(GOOGLE_CLIENT_ID='test-client-id.apps.googleusercontent.com')
class GoogleAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_new_candidate_is_created_with_profile(self, _verify):
        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'y' * 40, 'role': 'candidate'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['token'])
        self.assertEqual(body['user']['role'], 'candidate')
        self.assertEqual(body['user']['label'], 'Candidate')
        self.assertEqual(body['user']['name'], 'Anjali Menon')
        self.assertEqual(body['credentials']['username'], 'anjali')
        self.assertTrue(CandidateProfile.objects.filter(user__email='anjali@example.com').exists())

        user = User.objects.get(email='anjali@example.com')
        self.assertTrue(user.has_usable_password())
        self.assertEqual(user.google_sub, 'google-sub-123456')

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_clinic_registration_with_google_saves_details(self, _verify):
        response = self.client.post(
            '/api/auth/google/',
            {
                'credential': 'g' * 40,
                'role': 'clinic',
                'clinic_name': 'Smile Dental',
                'name': 'Anjali Menon',
                'email': 'work@smile.in',
                'phone': '+91 98765 43210',
                'password': 'Clinic@2026',
                'password_confirmation': 'Clinic@2026',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        user = User.objects.get(email='work@smile.in')
        self.assertEqual(body['user']['role'], 'clinic')
        self.assertTrue(user.check_password('Clinic@2026'))
        self.assertEqual(user.google_sub, 'google-sub-123456')

        profile = ClinicProfile.objects.get(user=user)
        self.assertEqual(profile.clinic_name, 'Smile Dental')
        self.assertEqual(profile.contact_name, 'Anjali Menon')
        self.assertEqual(profile.phone, '+91 98765 43210')

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_clinic_registration_rejects_password_mismatch(self, _verify):
        response = self.client.post(
            '/api/auth/google/',
            {
                'credential': 'g' * 40,
                'role': 'clinic',
                'clinic_name': 'Smile Dental',
                'name': 'Anjali Menon',
                'email': 'work@smile.in',
                'password': 'Clinic@2026',
                'password_confirmation': 'SomethingElse',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['field'], 'password_confirmation')

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_second_sign_in_does_not_duplicate(self, _verify):
        payload = {'credential': 'z' * 40, 'role': 'clinic'}
        self.client.post('/api/auth/google/', payload, format='json')
        self.client.post('/api/auth/google/', payload, format='json')
        self.assertEqual(User.objects.filter(email='anjali@example.com').count(), 1)

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_manual_candidate_can_sign_in_with_google_and_is_linked(self, _verify):
        user = User.objects.create_user(
            username='anjali@example.com', email='anjali@example.com',
            password='manual-pass-1', role=User.Role.CANDIDATE,
        )
        CandidateProfile.objects.create(user=user, full_name='Anjali Manual')

        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'm' * 40, 'role': 'candidate', 'intent': 'signin'},
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.content)
        user.refresh_from_db()
        self.assertEqual(user.google_sub, GOOGLE_PAYLOAD['sub'])
        self.assertEqual(user.candidate_profile.full_name, 'Anjali Manual')


    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_role_mismatch_is_rejected(self, _verify):
        User.objects.create(email='anjali@example.com', username='anjali',
                            role='candidate', google_sub='google-sub-123456')
        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'q' * 40, 'role': 'clinic'},
            format='json',
        )
        self.assertEqual(response.status_code, 409)

    @patch('authentication.views.verify_google_credential', return_value=GOOGLE_PAYLOAD)
    def test_operations_account_cannot_use_google(self, _verify):
        User.objects.create_superuser(username='suser', email='anjali@example.com', password='x')
        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'w' * 40, 'role': 'candidate'},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_operations_role_is_not_allowed(self):
        response = self.client.post(
            '/api/auth/google/',
            {'credential': 'v' * 40, 'role': 'operations'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)


class PasswordLoginTests(TestCase):
    def test_superuser_signs_in(self):
        User.objects.create_superuser(username='suser', email='suser@aurumhr.in', password='Aurum@2026')
        response = self.client.post(
            '/api/auth/login/',
            {'username': 'suser', 'password': 'Aurum@2026'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['user']['role'], 'operations')
        self.assertEqual(body['user']['label'], 'AURUM operations')
        self.assertTrue(body['token'])

    def test_wrong_password_is_rejected(self):
        User.objects.create_user(username='clinic1', email='c@example.com', password='correct-horse')
        response = self.client.post(
            '/api/auth/login/',
            {'username': 'clinic1', 'password': 'nope'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_email_login_works(self):
        User.objects.create_user(username='clinic1', email='c@example.com', password='correct-horse')
        response = self.client.post(
            '/api/auth/login/',
            {'username': 'c@example.com', 'password': 'correct-horse'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)


class SignupTests(TestCase):
    def test_clinic_signup_creates_profile(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'role': 'clinic',
                'email': 'smile@example.com',
                'password': 'strong-pass-1',
                'password_confirmation': 'strong-pass-1',
                'name': 'Dr. Ravi',
                'clinic_name': 'Smile Dental',
                'phone': '9847012345',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(ClinicProfile.objects.filter(clinic_name='Smile Dental').exists())
        self.assertEqual(response.json()['user']['role'], 'clinic')

    def test_candidate_signup_only_requires_email_and_returns_credentials(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'role': 'candidate',
                'email': 'anjali2@example.com',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['credentials']['username'], 'anjali2')
        self.assertTrue(body['credentials']['password'])
        self.assertTrue(CandidateProfile.objects.filter(full_name='anjali2').exists())

        login = self.client.post(
            '/api/auth/login/',
            {
                'username': body['credentials']['username'],
                'password': body['credentials']['password'],
                'role': 'candidate',
            },
            format='json',
        )
        self.assertEqual(login.status_code, 200, login.content)


class MeTests(TestCase):
    def test_me_requires_a_token(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

    def test_me_returns_the_signed_in_user(self):
        user = User.objects.create_user(username='clinic1', email='c@example.com',
                                        password='correct-horse', role='clinic')
        login = self.client.post('/api/auth/login/',
                                 {'username': 'clinic1', 'password': 'correct-horse'},
                                 format='json')
        token = login.json()['token']
        response = self.client.get('/api/auth/me/', HTTP_AUTHORIZATION=f'Token {token}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['role'], 'clinic')


@override_settings(GOOGLE_CLIENT_ID='aurum-client-id')
class GoogleVerificationTests(TestCase):
    def token(self, **claims):
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
        return f'header.{payload}.signature'

    def test_unverified_claims_are_read_for_diagnostics(self):
        token = self.token(aud='aurum-client-id')
        self.assertEqual(unverified_claims(token)['aud'], 'aurum-client-id')
        self.assertEqual(unverified_claims('not-a-jwt'), {})

    @patch('authentication.google.google_id_token.verify_oauth2_token', side_effect=ValueError('bad audience'))
    def test_wrong_audience_has_a_clear_error(self, _verify):
        token = self.token(aud='some-other-app', exp=time.time() + 3600)
        with self.assertRaises(GoogleAuthError) as caught:
            verify_google_credential(token)
        self.assertEqual(caught.exception.code, 'google_audience_mismatch')

    @patch('authentication.google.google_id_token.verify_oauth2_token', side_effect=ValueError('expired'))
    def test_expired_token_has_a_clear_error(self, _verify):
        token = self.token(aud='aurum-client-id', exp=time.time() - 120)
        with self.assertRaises(GoogleAuthError) as caught:
            verify_google_credential(token)
        self.assertEqual(caught.exception.code, 'google_token_expired')

    @patch('authentication.google.google_id_token.verify_oauth2_token', return_value={
        'sub': 'sub-1', 'email': 'Person@Example.com', 'email_verified': True,
        'iss': 'accounts.google.com',
    })
    def test_verified_payload_is_normalised(self, _verify):
        token = self.token(aud='aurum-client-id', exp=time.time() + 3600)
        payload = verify_google_credential(token)
        self.assertEqual(payload['email'], 'person@example.com')
