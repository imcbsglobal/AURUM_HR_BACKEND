"""Clinic operations directory."""
import re

from django.db import transaction
from rest_framework import status
from django.contrib.auth import get_user_model
from django.http import FileResponse
from django.urls import reverse
import mimetypes
from urllib.parse import quote
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import operations_only
from authentication.services import apply_verification_mode
from authentication.validation import InputError, invalid_input, read_text
from clinics.models import ClinicDocument, ClinicProfile

User = get_user_model()
EMAIL_PATTERN = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


def clinic_document_payload(document, request):
    token = getattr(getattr(request, 'auth', None), 'key', None)
    url = request.build_absolute_uri(reverse('clinic-document-file', kwargs={'pk': document.id}))
    if token:
        url = f'{url}?access_token={quote(token)}'
    return {
        'id': document.id,
        'name': document.original_name,
        'url': url,
        'uploaded_at': document.uploaded_at.isoformat(),
    }


def clinic_directory_payload(user, request=None):
    profile = getattr(user, 'clinic_profile', None)
    if profile is None:
        return None
    return {
        'id': user.id,
        'name': profile.clinic_name or user.display_name,
        'city': profile.city or '—',
        'contact': profile.contact_name or user.display_name,
        'email': user.email,
        'phone': profile.phone or '—',
        'licence': profile.licence_number or '—',
        'status': profile.verification_status,
        'rejection_reason': profile.rejection_reason,
        'joined': profile.created_at.strftime('%d %b %Y'),
        'username': user.username,
        'operations_managed': profile.operations_managed,
        'last_login': user.last_login.isoformat() if user.last_login else None,
        'documents': [clinic_document_payload(doc, request) for doc in profile.documents.all()] if request else [],
    }


class OperationsClinicsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = operations_only(request)
        if denied:
            return denied

        users = (
            User.objects.filter(role=User.Role.CLINIC, is_staff=False, is_superuser=False)
            .select_related('clinic_profile')
        )
        clinics = [
            payload for user in users
            if (payload := clinic_directory_payload(user, request)) is not None
        ]
        return Response({'clinics': clinics})

    def post(self, request):
        denied = operations_only(request)
        if denied:
            return denied
        data = request.data or {}
        try:
            clinic_name = read_text(data, 'clinic_name', max_length=140)
            contact_name = read_text(data, 'contact_name', required=False, max_length=120)
            username = read_text(data, 'username', required=False, max_length=150)
            email = read_text(data, 'email', max_length=254).lower()
            password = read_text(data, 'password', max_length=128)
            phone = read_text(data, 'phone', required=False, max_length=24)
            address = read_text(data, 'address', required=False, max_length=240)
            city = read_text(data, 'city', required=False, max_length=80)
            licence_number = read_text(data, 'licence_number', required=False, max_length=60)
        except InputError as exc:
            return invalid_input(exc)

        if len(password) < 8:
            return invalid_input(InputError('Password must be at least 8 characters.', 'password'))
        if not EMAIL_PATTERN.match(email):
            return invalid_input(InputError('Enter a valid Google/email address.', 'email'))
        if len(email) > 150:
            return invalid_input(InputError('Email address must be 150 characters or fewer.', 'email'))
        # Manual clinic accounts use the complete email as their username so
        # the credentials shown to the operator match the login identifier.
        username = email
        if User.objects.filter(username__iexact=username).exists():
            return invalid_input(InputError('That username is already in use.', 'username', 'username_taken'))
        if User.objects.filter(email__iexact=email).exists():
            return invalid_input(InputError('That email is already registered.', 'email', 'email_taken'))

        with transaction.atomic():
            first_name, _, last_name = contact_name.partition(' ')
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=User.Role.CLINIC,
                first_name=first_name,
                last_name=last_name,
                email_verified=False,
            )
            profile = ClinicProfile.objects.create(
                user=user,
                clinic_name=clinic_name,
                contact_name=contact_name,
                phone=phone,
                address=address,
                city=city,
                licence_number=licence_number,
                operations_managed=True,
                verification_status=ClinicProfile.Verification.PENDING,
                is_verified=False,
            )
            apply_verification_mode(user)

        return Response(clinic_directory_payload(user, request), status=status.HTTP_201_CREATED)


class OperationsClinicManageView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, user_id):
        denied = operations_only(request)
        if denied:
            return denied
        user = User.objects.filter(
            id=user_id,
            role=User.Role.CLINIC,
            is_staff=False,
            is_superuser=False,
        ).first()
        if user is None or not getattr(user, 'clinic_profile', None) or not user.clinic_profile.operations_managed:
            return Response(
                {'detail': 'Only manually created clinic accounts can be deleted.', 'code': 'not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        # User deletion cascades the clinic profile, vacancies, applications,
        # documents and the clinic's authentication tokens via their FKs.
        user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request, user_id):
        denied = operations_only(request)
        if denied:
            return denied
        user = User.objects.filter(
            id=user_id,
            role=User.Role.CLINIC,
            is_staff=False,
            is_superuser=False,
        ).select_related('clinic_profile').first()
        if user is None or not hasattr(user, 'clinic_profile') or not user.clinic_profile.operations_managed:
            return Response(
                {'detail': 'Only manually created clinic accounts can be edited.', 'code': 'not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        data = request.data or {}
        field_limits = {
            'clinic_name': 140, 'contact_name': 120, 'phone': 24,
            'address': 240, 'city': 80, 'licence_number': 60,
        }
        try:
            values = {
                field: read_text(data, field, required=field == 'clinic_name', max_length=limit)
                for field, limit in field_limits.items()
            }
            email = read_text(data, 'email', max_length=254).lower()
            password = read_text(data, 'password', required=False, max_length=128)
        except InputError as exc:
            return invalid_input(exc)
        if not EMAIL_PATTERN.match(email):
            return invalid_input(InputError('Enter a valid Google/email address.', 'email'))
        if password and len(password) < 8:
            return invalid_input(InputError('Password must be at least 8 characters.', 'password'))
        if User.objects.filter(email__iexact=email).exclude(id=user.id).exists():
            return invalid_input(InputError('That email is already registered.', 'email', 'email_taken'))

        first_name, _, last_name = values['contact_name'].partition(' ')
        email_changed = user.email.lower() != email
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        if email_changed:
            # A changed email must be linked to its new Google account on the
            # next Google sign-in, rather than retaining the old Google subject.
            user.google_sub = None
            user.email_verified = False
        if password:
            user.set_password(password)
        user.save(update_fields=['email', 'first_name', 'last_name', 'google_sub', 'email_verified', 'password'])
        profile = user.clinic_profile
        for field, value in values.items():
            setattr(profile, field, value)
        profile.save(update_fields=list(values))
        return Response(clinic_directory_payload(user, request))


class OperationsClinicVerificationView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, user_id):
        denied = operations_only(request)
        if denied:
            return denied
        try:
            status_value = read_text(request.data or {}, 'status', max_length=20)
            rejection_reason = read_text(request.data or {}, 'rejection_reason', required=False, max_length=1000)
        except InputError as exc:
            return invalid_input(exc)
        allowed = {
            'Verified': ClinicProfile.Verification.VERIFIED,
            'Pending': ClinicProfile.Verification.PENDING,
            'Rejected': ClinicProfile.Verification.REJECTED,
        }
        if status_value not in allowed:
            return Response(
                {'detail': 'Status must be Verified, Pending, or Rejected.', 'code': 'invalid_status'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = User.objects.filter(id=user_id, role=User.Role.CLINIC).select_related('clinic_profile').first()
        if user is None or not hasattr(user, 'clinic_profile'):
            return Response({'detail': 'Clinic not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        profile = user.clinic_profile
        profile.verification_status = allowed[status_value]
        profile.is_verified = profile.verification_status == ClinicProfile.Verification.VERIFIED
        profile.rejection_reason = rejection_reason if status_value == 'Rejected' else ''
        profile.save(update_fields=['verification_status', 'is_verified', 'rejection_reason'])
        return Response(clinic_directory_payload(user, request))


class ClinicProfileView(APIView):
    """Get or update the authenticated clinic's own profile."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.CLINIC:
            return Response({'detail': 'Not a clinic account.', 'code': 'forbidden'}, status=status.HTTP_403_FORBIDDEN)
        profile = getattr(request.user, 'clinic_profile', None)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            'id': profile.id,
            'clinic_name': profile.clinic_name,
            'contact_name': profile.contact_name,
            'phone': profile.phone,
            'address': profile.address,
            'city': profile.city,
            'licence_number': profile.licence_number,
            'verification_status': profile.verification_status,
            'rejection_reason': profile.rejection_reason,
            'is_verified': profile.is_verified,
            'qr_enabled': profile.qr_enabled,
            'documents_count': profile.documents.count(),
        })

    def patch(self, request):
        if request.user.role != User.Role.CLINIC:
            return Response({'detail': 'Not a clinic account.', 'code': 'forbidden'}, status=status.HTTP_403_FORBIDDEN)
        profile = getattr(request.user, 'clinic_profile', None)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data or {}
        update_fields = []
        field_limits = {
            'clinic_name': 140,
            'contact_name': 120,
            'phone': 24,
            'address': 240,
            'city': 80,
            'licence_number': 60,
        }
        for field, max_length in field_limits.items():
            if field in data:
                try:
                    value = read_text(data, field, required=field == 'clinic_name', max_length=max_length)
                except InputError as exc:
                    return invalid_input(exc)
                setattr(profile, field, value)
                update_fields.append(field)

        if 'qr_enabled' in data:
            profile.qr_enabled = bool(data['qr_enabled'])
            update_fields.append('qr_enabled')
        if update_fields:
            profile.save(update_fields=update_fields)
        return Response({
            'id': profile.id,
            'clinic_name': profile.clinic_name,
            'contact_name': profile.contact_name,
            'phone': profile.phone,
            'address': profile.address,
            'city': profile.city,
            'licence_number': profile.licence_number,
            'verification_status': profile.verification_status,
            'rejection_reason': profile.rejection_reason,
            'is_verified': profile.is_verified,
            'qr_enabled': profile.qr_enabled,
            'documents_count': profile.documents.count(),
        })


class ClinicDocumentsView(APIView):
    permission_classes = [IsAuthenticated]

    def _profile(self, request):
        if request.user.role != User.Role.CLINIC:
            return None
        return getattr(request.user, 'clinic_profile', None)

    def get(self, request):
        profile = self._profile(request)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'documents': [clinic_document_payload(doc, request) for doc in profile.documents.all()]})

    def post(self, request):
        profile = self._profile(request)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        if profile.is_verified or profile.verification_status == ClinicProfile.Verification.VERIFIED:
            return Response(
                {'detail': 'Verification documents are locked after clinic verification.', 'code': 'documents_locked'},
                status=status.HTTP_403_FORBIDDEN,
            )
        files = request.FILES.getlist('documents')
        if not files:
            return Response({'detail': 'Choose at least one PDF or image.', 'code': 'missing_documents'}, status=status.HTTP_400_BAD_REQUEST)
        created = []
        for uploaded in files:
            content_type = uploaded.content_type or ''
            if not (content_type == 'application/pdf' or content_type.startswith('image/')):
                return Response({'detail': 'Only PDF and image files are allowed.', 'code': 'invalid_document'}, status=status.HTTP_400_BAD_REQUEST)
            if uploaded.size > 10 * 1024 * 1024:
                return Response({'detail': 'Each document must be 10 MB or smaller.', 'code': 'document_too_large'}, status=status.HTTP_400_BAD_REQUEST)
            created.append(ClinicDocument.objects.create(clinic=profile, file=uploaded, original_name=uploaded.name[:255]))
        return Response({'documents': [clinic_document_payload(doc, request) for doc in created]}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        profile = self._profile(request)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        if profile.is_verified or profile.verification_status == ClinicProfile.Verification.VERIFIED:
            return Response(
                {'detail': 'Verification documents are locked after clinic verification.', 'code': 'documents_locked'},
                status=status.HTTP_403_FORBIDDEN,
            )
        document = profile.documents.filter(id=request.data.get('id')).first()
        if document is None:
            return Response({'detail': 'Document not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        document.file.delete(save=False)
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClinicDocumentFileView(APIView):
    """Stream a clinic document through the app instead of exposing R2 URLs."""
    permission_classes = []

    def get(self, request, pk):
        document = ClinicDocument.objects.select_related('clinic__user').filter(id=pk).first()
        if document is None:
            return Response({'detail': 'Document not found.'}, status=status.HTTP_404_NOT_FOUND)
        access_token = request.query_params.get('access_token')
        if not request.user.is_authenticated:
            from rest_framework.authtoken.models import Token
            token = Token.objects.filter(key=access_token).select_related('user').first()
            if token is None:
                return Response({'detail': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)
            request.user = token.user
        if not (request.user.is_superuser or request.user.is_staff or request.user.id == document.clinic.user_id):
            return Response({'detail': 'You do not have access to this document.'}, status=status.HTTP_403_FORBIDDEN)
        document.file.open('rb')
        content_type = mimetypes.guess_type(document.original_name)[0] or 'application/octet-stream'
        return FileResponse(document.file, content_type=content_type, as_attachment=False, filename=document.original_name)

