"""Clinic operations directory."""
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
from authentication.validation import InputError, invalid_input, read_text
from clinics.models import ClinicDocument, ClinicProfile

User = get_user_model()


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

