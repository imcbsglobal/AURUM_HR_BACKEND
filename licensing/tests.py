from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from .services import fetch_license_status


@override_settings(
    LICENSE_API_URL='https://activate.imcbs.com/mobileapp/api/project/customdev/',
    LICENSE_CUSTOMER_NAME='Aurum',
    LICENSE_CLIENT_ID='hiringaurum@gmail.com',
)
class LicenseServiceTests(SimpleTestCase):
    @patch('licensing.services.requests.get')
    def test_matches_aurum_and_requires_active_non_expired_license(self, get):
        get.return_value.json.return_value = {
            'success': True,
            'customers': [{
                'customer_name': 'Aurum ',
                'client_id': 'hiringaurum@gmail.com',
                'status': 'Active',
                'license_validity': {'is_expired': False, 'expiry_date': '2027-12-09', 'remaining_days': 364},
            }, {
                'customer_name': 'Other customer',
                'client_id': 'other@example.com',
                'status': 'Inactive',
                'license_validity': {'is_expired': False},
            }],
        }

        self.assertTrue(fetch_license_status()['licensed'])

    @patch('licensing.services.requests.get')
    def test_expired_license_is_not_licensed(self, get):
        get.return_value.json.return_value = {
            'success': True,
            'customers': [{
                'customer_name': 'Aurum',
                'client_id': 'hiringaurum@gmail.com',
                'status': 'Active',
                'license_validity': {'is_expired': True},
            }],
        }

        self.assertFalse(fetch_license_status()['licensed'])

    @patch('licensing.services.requests.get')
    def test_active_license_accepts_nested_payload_and_string_boolean(self, get):
        get.return_value.json.return_value = {
            'success': 'true',
            'data': {
                'customers': [{
                    'customerName': 'Aurum',
                    'clientId': 'hiringaurum@gmail.com',
                    'status': 'ACTIVE',
                    'licenseValidity': {'isExpired': 'false'},
                }],
            },
        }

        self.assertTrue(fetch_license_status()['licensed'])

    @patch('licensing.services.requests.get')
    def test_single_active_project_record_does_not_require_identifiers(self, get):
        get.return_value.json.return_value = {
            'customers': [{
                'status': 'Active',
                'license_validity': {'is_expired': False},
            }],
        }

        self.assertTrue(fetch_license_status()['licensed'])

