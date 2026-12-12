"""Login, registration and token endpoints for every AURUM role."""
import logging
import re
import secrets

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.db import transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from django.utils import timezone

from authentication.google import GoogleAuthError, google_login_enabled, verify_google_credential
from authentication.models import VerificationSettings
from authentication.permissions import operations_only
from authentication.services import apply_verification_mode, auth_payload, ensure_profile, split_name, user_payload
from authentication.validation import InputError, input_data, invalid_input, read_secret, read_text
from candidates.models import CandidateProfile
from clinics.models import ClinicProfile

logger = logging.getLogger(__name__)

User = get_user_model()

EMAIL_PATTERN = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
GOOGLE_ROLES = (User.Role.CLINIC, User.Role.CANDIDATE)


def verification_settings_payload(config):
    return {
        'clinic_verification': config.clinic_verification_mode,
        'candidate_verification': config.candidate_verification_mode,
    }


class LoginThrottle(AnonRateThrottle):
    scope = 'login'


class GoogleThrottle(AnonRateThrottle):
    scope = 'google'


def parse_google(data):
    credential = read_text(data, 'credential')
    if len(credential) < 20:
        raise InputError('That is not a Google credential.', 'credential')
    role = read_text(data, 'role')
    if role not in GOOGLE_ROLES:
        raise InputError(
            'Google sign-in is only available for clinics and candidates.',
            'role',
            'role_not_allowed',
        )

    # 'signin' must match an existing account; 'register' is allowed to create one.
    intent = read_text(data, 'intent', required=False, default='register') or 'register'
    if intent not in ('signin', 'register'):
        intent = 'register'

    # A Google sign-in only needs the credential and role. Registration may
    # include profile/password fields, but requiring those fields on sign-in
    # prevents manually-created accounts from being linked to Google.
    details = {}
    if intent == 'signin':
        return credential, role, intent, details

    if role == User.Role.CLINIC and data.get('clinic_name'):
        details = {
            'clinic_name': read_text(data, 'clinic_name', max_length=140),
            'name': read_text(data, 'name', max_length=120),
            'email': read_text(data, 'email', max_length=254).lower(),
            'phone': read_text(data, 'phone', required=False, max_length=24),
            'password': read_secret(data, 'password', min_length=8),
        }
        if not EMAIL_PATTERN.match(details['email']):
            raise InputError('Enter a valid email address.', 'email')
        if data.get('password_confirmation') != details['password']:
            raise InputError('Passwords do not match.', 'password_confirmation')
    elif role == User.Role.CANDIDATE and any(
        field in data for field in ('name', 'email', 'phone', 'specialty', 'password')
    ):
        details = {
            'name': read_text(data, 'name', max_length=120),
            'email': read_text(data, 'email', max_length=254).lower(),
            'phone': read_text(data, 'phone', required=False, max_length=24),
            'specialty': read_text(data, 'specialty', required=False, max_length=80),
            'password': read_secret(data, 'password', min_length=8),
        }
        if not EMAIL_PATTERN.match(details['email']):
            raise InputError('Enter a valid email address.', 'email')
        if data.get('password_confirmation') != details['password']:
            raise InputError('Passwords do not match.', 'password_confirmation')
    return credential, role, intent, details


def parse_login(data):
    identifier = read_text(data, 'username')
    password = read_secret(data, 'password')
    return identifier, password


def parse_signup(data):
    role = read_text(data, 'role')
    if role not in GOOGLE_ROLES:
        raise InputError('Choose either a clinic or a candidate account.', 'role')

    email = read_text(data, 'email', max_length=254).lower()
    if not EMAIL_PATTERN.match(email):
        raise InputError('Enter a valid email address.', 'email')
    if User.objects.filter(email__iexact=email).exists():
        raise InputError('An account with this email already exists.', 'email', 'email_taken')

    if role == User.Role.CANDIDATE:
        return {
            'role': role,
            'email': email,
            'name': read_text(data, 'name', max_length=120),
            'password': read_secret(data, 'password', min_length=8),
            'password_confirmation': read_secret(data, 'password_confirmation', min_length=8),
            'phone': read_text(data, 'phone', required=False, max_length=24),
            'specialty': read_text(data, 'specialty', required=False, max_length=80),
            'registration_number': '',
        }

    values = {
        'role': role,
        'email': email,
        'password': read_secret(data, 'password', min_length=8),
        'password_confirmation': read_secret(data, 'password_confirmation', min_length=8),
        'name': read_text(data, 'name', max_length=120),
        'phone': read_text(data, 'phone', required=False, max_length=24),
        'clinic_name': read_text(data, 'clinic_name', required=False, max_length=140),
        'specialty': read_text(data, 'specialty', required=False, max_length=80),
        'registration_number': read_text(
            data, 'registration_number', required=False, max_length=60
        ),
    }
    if values['password'] != values['password_confirmation']:
        raise InputError('Passwords do not match.', 'password_confirmation')
    if role == User.Role.CLINIC and not values['clinic_name']:
        raise InputError('Clinic name is required.', 'clinic_name')
    return values


@method_decorator(csrf_exempt, name='dispatch')
class GoogleAuthView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [GoogleThrottle]

    def post(self, request):
        try:
            credential, role, intent, clinic_details = parse_google(input_data(request))
        except InputError as exc:
            return invalid_input(exc)

        try:
            payload = verify_google_credential(credential)
        except GoogleAuthError as exc:
            payload = {'detail': exc.message, 'code': exc.code}
            if settings.DEBUG and exc.reason:
                payload['reason'] = exc.reason
            return Response(payload, status=exc.status)

        google_email = payload['email']
        email = clinic_details.get('email') or google_email
        google_sub = payload['sub']
        first, last = split_name(payload)
        if clinic_details:
            first, _, last = clinic_details['name'].partition(' ')
        avatar = payload.get('picture', '')
        full_name = clinic_details['name'] if clinic_details else f'{first} {last}'.strip()
        account_credentials = None

        with transaction.atomic():
            user = User.objects.filter(google_sub=google_sub).first()

            if user is None:
                user = User.objects.filter(email__iexact=google_email).first()
                if user is None and clinic_details and User.objects.filter(email__iexact=email).exists():
                    return invalid_input(
                        InputError('An account with this email already exists.', 'email', 'email_taken')
                    )
                if user is not None:
                    if user.is_superuser or user.effective_role == User.Role.OPERATIONS:
                        return Response(
                            {'detail': 'This account belongs to the AURUM operations console.',
                             'code': 'role_conflict'},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                    if user.effective_role != role:
                        return Response(
                            {'detail': f'This Google address is registered as a '
                                       f'{user.role_label.lower()}. Use the '
                                       f'{user.role_label.lower()} tab instead.',
                             'code': 'role_mismatch'},
                            status=status.HTTP_409_CONFLICT,
                        )
                    if intent == 'register':
                        return invalid_input(
                            InputError('This Google email is already registered. Sign in instead.', 'email', 'email_taken')
                        )
                    user.google_sub = google_sub
                    user.avatar_url = avatar or user.avatar_url
                    user.email_verified = True
                    if clinic_details:
                        user.first_name = first
                        user.last_name = last
                    else:
                        if not user.first_name and first:
                            user.first_name = first
                        if not user.last_name and last:
                            user.last_name = last
                    user.save(update_fields=['google_sub', 'avatar_url', 'email_verified',
                                             'first_name', 'last_name'])
                else:
                    if intent == 'signin':
                        return Response(
                            {
                                'detail': 'No account found for this Google email. '
                                          'Create an account to continue.',
                                'code': 'account_not_found',
                            },
                            status=status.HTTP_404_NOT_FOUND,
                        )
                    password = clinic_details.get('password') if clinic_details else ''
                    generated_password = (
                        self._generated_password() if role == User.Role.CANDIDATE and not password else None
                    )
                    user = User.objects.create_google_user(
                        email=email,
                        role=role,
                        first_name=first,
                        last_name=last,
                        google_sub=google_sub,
                        avatar_url=avatar,
                        password=password or generated_password,
                    )
                    if role == User.Role.CANDIDATE:
                        account_credentials = self._credentials(
                            user.username, password or generated_password
                        )
            else:
                if user.effective_role != role:
                    return Response(
                        {'detail': f'This Google account is registered as a '
                                   f'{user.role_label.lower()}. Use that tab instead.',
                         'code': 'role_mismatch'},
                        status=status.HTTP_409_CONFLICT,
                    )
                if intent == 'register':
                    return invalid_input(
                        InputError('This Google email is already registered. Sign in instead.', 'email', 'email_taken')
                    )
                fields = []
                if avatar and user.avatar_url != avatar:
                    user.avatar_url = avatar
                    fields.append('avatar_url')
                if not user.email_verified:
                    user.email_verified = True
                    fields.append('email_verified')
                if clinic_details:
                    if user.first_name != first:
                        user.first_name = first
                        fields.append('first_name')
                    if user.last_name != last:
                        user.last_name = last
                        fields.append('last_name')
                if fields:
                    user.save(update_fields=fields)

            if clinic_details and clinic_details.get('password'):
                user.set_password(clinic_details['password'])
                user.save(update_fields=['password'])

            if role == User.Role.CANDIDATE and not user.has_usable_password():
                generated_password = self._generated_password()
                user.set_password(generated_password)
                user.save(update_fields=['password'])
                account_credentials = self._credentials(user.username, generated_password)

            if not user.is_active:
                return Response(
                    {'detail': 'This account has been disabled.', 'code': 'inactive'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            ensure_profile(user, role, full_name)
            if clinic_details and role == User.Role.CLINIC:
                profile = user.clinic_profile
                fields = []
                if profile.clinic_name != clinic_details['clinic_name']:
                    profile.clinic_name = clinic_details['clinic_name']
                    fields.append('clinic_name')
                if clinic_details['name'] and profile.contact_name != clinic_details['name']:
                    profile.contact_name = clinic_details['name']
                    fields.append('contact_name')
                if clinic_details['phone'] and profile.phone != clinic_details['phone']:
                    profile.phone = clinic_details['phone']
                    fields.append('phone')
                if fields:
                    profile.save(update_fields=fields)
            if clinic_details and role == User.Role.CANDIDATE:
                profile = user.candidate_profile
                fields = []
                for field in ('phone', 'specialty'):
                    value = clinic_details.get(field, '')
                    if value and getattr(profile, field) != value:
                        setattr(profile, field, value)
                        fields.append(field)
                if fields:
                    profile.save(update_fields=fields)
            apply_verification_mode(user)
            token, _ = Token.objects.get_or_create(user=user)

        logger.info('Google sign-in: %s as %s', google_email, role)
        return Response(auth_payload(user, token, account_credentials), status=status.HTTP_200_OK)

    @staticmethod
    def _generated_password():
        return f'Aurum-{secrets.token_urlsafe(10)}'

    @staticmethod
    def _credentials(username, password):
        return {'username': username, 'password': password}


class SignupView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        try:
            values = parse_signup(input_data(request))
        except InputError as exc:
            return invalid_input(exc)

        with transaction.atomic():
            generated_password = self._generated_password() if values['role'] == User.Role.CANDIDATE and not values.get('password') else ''
            user = User.objects.create_user(
                username=self._unique_username(values['email']),
                email=values['email'],
                password=generated_password or values.get('password', ''),
                role=values['role'],
            )
            first, _, last = values['name'].partition(' ')
            user.first_name = first
            user.last_name = last
            user.save(update_fields=['first_name', 'last_name'])

            if values['role'] == User.Role.CLINIC:
                ClinicProfile.objects.create(
                    user=user,
                    clinic_name=values['clinic_name'],
                    contact_name=values['name'],
                    phone=values['phone'],
                )
            else:
                CandidateProfile.objects.create(
                    user=user,
                    full_name=values['name'],
                    phone=values['phone'],
                    specialty=values['specialty'],
                    registration_number=values['registration_number'],
                )

            apply_verification_mode(user)
            token, _ = Token.objects.get_or_create(user=user)

        credentials = (
            self._credentials(user.username, generated_password)
            if generated_password
            else None
        )
        return Response(auth_payload(user, token, credentials), status=status.HTTP_201_CREATED)

    @staticmethod
    def _unique_username(email):
        return email

    @staticmethod
    def _generated_password():
        return f'Aurum-{secrets.token_urlsafe(10)}'

    @staticmethod
    def _credentials(username, password):
        return {'username': username, 'password': password}


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        try:
            identifier, password = parse_login(input_data(request))
        except InputError as exc:
            return invalid_input(exc)

        account = (
            User.objects.filter(username__iexact=identifier).first()
            or User.objects.filter(email__iexact=identifier).first()
        )
        user = authenticate(request, username=account.username, password=password) if account else None

        if user is None:
            return Response(
                {'detail': 'Incorrect username or password.', 'code': 'invalid_credentials'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not user.is_active:
            return Response(
                {'detail': 'This account has been disabled.', 'code': 'inactive'},
                status=status.HTTP_403_FORBIDDEN,
            )

        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        requested_role = input_data(request).get('role')
        if requested_role in GOOGLE_ROLES and user.effective_role != requested_role:
            return Response(
                {
                    'detail': f'This account is registered as a {user.role_label.lower()}. '
                    f'Use the {user.role_label.lower()} sign-in page instead.',
                    'code': 'role_mismatch',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        apply_verification_mode(user)
        token, _ = Token.objects.get_or_create(user=user)
        return Response(auth_payload(user, token), status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(user_payload(request.user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class VerificationSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def _config(self, request):
        denied = operations_only(request)
        if denied:
            return None, denied
        config, _ = VerificationSettings.objects.get_or_create(pk=1)
        return config, None

    def get(self, request):
        config, denied = self._config(request)
        if denied:
            return denied
        return Response(verification_settings_payload(config))

    def patch(self, request):
        config, denied = self._config(request)
        if denied:
            return denied
        data = request.data or {}
        fields = []
        for key, field in (
            ('clinic_verification', 'clinic_verification_mode'),
            ('candidate_verification', 'candidate_verification_mode'),
        ):
            if key not in data:
                continue
            value = str(data.get(key) or '').strip().lower()
            if value not in VerificationSettings.Mode.values:
                return Response(
                    {'detail': 'Verification mode must be automatic or manual.', 'code': 'invalid_mode', 'field': key},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            setattr(config, field, value)
            fields.append(field)
        if fields:
            config.save(update_fields=[*fields, 'updated_at'])
        return Response(verification_settings_payload(config))


@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    return Response({'service': 'aurum-hr-api', 'status': 'ok', 'google': google_login_enabled()})


@api_view(['GET'])
@permission_classes([AllowAny])
def google_config(request):
    return Response({'enabled': google_login_enabled()})
