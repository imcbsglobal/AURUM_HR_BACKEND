"""Google ID token verification.

The React app receives a Google Identity Services credential (a signed JWT) and
posts it here. Nothing is trusted until Google's public keys confirm the token,
the audience matches our client id, and the issuer is Google.
"""
import base64
import json
import logging
import time

from django.conf import settings
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

logger = logging.getLogger(__name__)

VALID_ISSUERS = {'accounts.google.com', 'https://accounts.google.com'}
CLOCK_SKEW_SECONDS = 60


class GoogleAuthError(Exception):
    """Raised when a Google credential cannot be trusted."""

    def __init__(self, message, code='invalid_credential', status=400, reason=''):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.reason = reason


def google_login_enabled():
    return bool(getattr(settings, 'GOOGLE_CLIENT_ID', ''))


def configured_client_ids():
    """Allow more than one client id so a rotated id can be rolled out safely."""
    raw = getattr(settings, 'GOOGLE_CLIENT_ID', '')
    return [item.strip() for item in raw.split(',') if item.strip()]


def unverified_claims(credential):
    """Read JWT claims for diagnostics only; never used to trust a sign-in."""
    try:
        payload = credential.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        return claims if isinstance(claims, dict) else {}
    except (IndexError, TypeError, ValueError):
        return {}


def verify_google_credential(credential):
    """Return the verified Google payload, or raise GoogleAuthError."""
    client_ids = configured_client_ids()
    if not client_ids:
        raise GoogleAuthError(
            'Google sign-in is not configured on the server yet.',
            code='google_not_configured',
            status=503,
        )

    payload = None
    last_error = None
    for client_id in client_ids:
        try:
            payload = google_id_token.verify_oauth2_token(
                credential,
                google_requests.Request(),
                client_id,
                clock_skew_in_seconds=CLOCK_SKEW_SECONDS,
            )
            break
        except (ValueError, google_exceptions.GoogleAuthError) as exc:
            last_error = exc

    if payload is None:
        claims = unverified_claims(credential)
        logger.warning('Rejected Google credential: %s (aud=%s)', last_error, claims.get('aud'))
        audience = claims.get('aud')
        audiences = audience if isinstance(audience, list) else [audience]
        if not any(item in client_ids for item in audiences):
            raise GoogleAuthError(
                'This Google sign-in was issued for a different app. Refresh the page and try again.',
                code='google_audience_mismatch',
            ) from last_error
        expiry = claims.get('exp')
        if isinstance(expiry, (int, float)) and expiry < time.time() - CLOCK_SKEW_SECONDS:
            raise GoogleAuthError(
                'This Google sign-in has expired. Please try again.',
                code='google_token_expired',
            ) from last_error
        raise GoogleAuthError(
            'Google could not verify this sign-in.',
            code='invalid_credential',
            reason=str(last_error),
        ) from last_error

    if payload.get('iss') not in VALID_ISSUERS:
        raise GoogleAuthError('Unexpected Google token issuer.', code='invalid_credential')

    email = (payload.get('email') or '').strip().lower()
    if not email:
        raise GoogleAuthError('That Google account has no email address.', code='missing_email')
    if not payload.get('email_verified', False):
        raise GoogleAuthError('That Google email address is not verified.', code='unverified_email')
    if not payload.get('sub'):
        raise GoogleAuthError('That Google account has no subject id.', code='invalid_credential')

    payload['email'] = email
    return payload
