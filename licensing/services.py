"""License validation against the IMCBS licensing service."""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def _is_active_customer(customer):
    validity = customer.get('license_validity') or {}
    status = str(customer.get('status') or '').strip().lower()
    return status == 'active' and validity.get('is_expired') is False


def fetch_license_status():
    """Return the Aurum customer license state, failing closed on bad upstream data."""
    try:
        response = requests.get(
            settings.LICENSE_API_URL,
            timeout=settings.LICENSE_API_TIMEOUT,
            headers={'Accept': 'application/json'},
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning('License service unavailable: %s', exc)
        return {
            'licensed': False,
            'reason': 'service_unavailable',
            'message': 'License verification is temporarily unavailable.',
        }

    if payload.get('success') is not True:
        return {
            'licensed': False,
            'reason': 'invalid_response',
            'message': 'The license service returned an invalid response.',
        }

    expected_client_id = settings.LICENSE_CLIENT_ID.strip().lower()
    expected_customer_name = settings.LICENSE_CUSTOMER_NAME.strip().lower()
    customer = next(
        (
            item for item in (payload.get('customers') or [])
            if str(item.get('client_id') or '').strip().lower() == expected_client_id
            and str(item.get('customer_name') or '').strip().lower() == expected_customer_name
        ),
        None,
    )

    if customer is None:
        return {
            'licensed': False,
            'reason': 'customer_not_found',
            'message': 'This Aurum project does not have a matching license.',
        }

    validity = customer.get('license_validity') or {}
    licensed = _is_active_customer(customer)
    return {
        'licensed': licensed,
        'reason': 'active' if licensed else 'inactive_or_expired',
        'message': '' if licensed else 'The Aurum license is inactive or expired.',
        'customer_name': customer.get('customer_name', '').strip(),
        'client_id': customer.get('client_id', '').strip(),
        'package': customer.get('package', ''),
        'status': customer.get('status', ''),
        'expiry_date': validity.get('expiry_date'),
        'remaining_days': validity.get('remaining_days'),
        'is_expired': validity.get('is_expired'),
    }

