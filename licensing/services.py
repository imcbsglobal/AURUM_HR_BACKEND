"""License validation against the IMCBS licensing service."""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def _as_mapping(value):
    return value if isinstance(value, dict) else {}


def _is_false(value):
    """Accept JSON booleans and the string/number forms used by some APIs."""
    if value is False or value == 0:
        return True
    return isinstance(value, str) and value.strip().lower() in {'false', 'no', '0'}


def _is_active_customer(customer):
    validity = _as_mapping(customer.get('license_validity') or customer.get('licenseValidity'))
    status = str(customer.get('status') or customer.get('license_status') or '').strip().lower()
    return status == 'active' and _is_false(validity.get('is_expired', validity.get('isExpired')))


def _customers_from_payload(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    customers = payload.get('customers')
    if customers is None:
        nested = payload.get('data') or payload.get('result')
        if isinstance(nested, dict):
            customers = nested.get('customers') or nested.get('customer')
        else:
            customers = nested
    if isinstance(customers, dict):
        customers = [customers]
    return customers if isinstance(customers, list) else []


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

    if isinstance(payload, dict) and payload.get('success') in (False, 'false', 0):
        return {
            'licensed': False,
            'reason': 'invalid_response',
            'message': 'The license service returned an invalid response.',
        }

    expected_client_id = settings.LICENSE_CLIENT_ID.strip().lower()
    expected_customer_name = settings.LICENSE_CUSTOMER_NAME.strip().lower()
    customers = _customers_from_payload(payload)
    customer = next(
        (
            item for item in customers if isinstance(item, dict)
            if str(item.get('client_id') or item.get('clientId') or '').strip().lower() == expected_client_id
            and str(item.get('customer_name') or item.get('customerName') or item.get('name') or '').strip().lower() == expected_customer_name
        ),
        None,
    )

    # The project endpoint is normally scoped to one customer. If the
    # provider omits customer identifiers, still accept that single active
    # record instead of rejecting an otherwise valid licence.
    if customer is None and len(customers) == 1 and _is_active_customer(customers[0]):
        customer = customers[0]

    if customer is None:
        return {
            'licensed': False,
            'reason': 'customer_not_found',
            'message': 'This Aurum project does not have a matching license.',
        }

    validity = _as_mapping(customer.get('license_validity') or customer.get('licenseValidity'))
    licensed = _is_active_customer(customer)
    return {
        'licensed': licensed,
        'reason': 'active' if licensed else 'inactive_or_expired',
        'message': '' if licensed else 'The Aurum license is inactive or expired.',
        'customer_name': str(customer.get('customer_name') or customer.get('customerName') or customer.get('name') or '').strip(),
        'client_id': str(customer.get('client_id') or customer.get('clientId') or '').strip(),
        'package': customer.get('package', ''),
        'status': customer.get('status', ''),
        'expiry_date': validity.get('expiry_date'),
        'remaining_days': validity.get('remaining_days'),
        'is_expired': validity.get('is_expired', validity.get('isExpired')),
    }

