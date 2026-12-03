"""Clinic operations directory."""
from rest_framework import status
from django.contrib.auth import get_user_model
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import operations_only
from authentication.validation import InputError, invalid_input, read_text
from clinics.models import ClinicProfile

User = get_user_model()


def clinic_directory_payload(user):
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
        'joined': profile.created_at.strftime('%d %b %Y'),
        'username': user.username,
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
            if (payload := clinic_directory_payload(user)) is not None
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
        profile.save(update_fields=['verification_status', 'is_verified'])
        return Response(clinic_directory_payload(user))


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
            'city': profile.city,
            'licence_number': profile.licence_number,
            'verification_status': profile.verification_status,
            'is_verified': profile.is_verified,
            'qr_enabled': profile.qr_enabled,
        })

    def patch(self, request):
        if request.user.role != User.Role.CLINIC:
            return Response({'detail': 'Not a clinic account.', 'code': 'forbidden'}, status=status.HTTP_403_FORBIDDEN)
        profile = getattr(request.user, 'clinic_profile', None)
        if profile is None:
            return Response({'detail': 'Clinic profile not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data or {}
        # Only allow updating qr_enabled for now (other fields have separate endpoints)
        if 'qr_enabled' in data:
            try:
                profile.qr_enabled = bool(data['qr_enabled'])
            except (ValueError, TypeError):
                return Response({'detail': 'qr_enabled must be a boolean.', 'code': 'invalid_input'}, status=status.HTTP_400_BAD_REQUEST)
            profile.save(update_fields=['qr_enabled'])

        return Response({
            'id': profile.id,
            'clinic_name': profile.clinic_name,
            'contact_name': profile.contact_name,
            'phone': profile.phone,
            'city': profile.city,
            'licence_number': profile.licence_number,
            'verification_status': profile.verification_status,
            'is_verified': profile.is_verified,
            'qr_enabled': profile.qr_enabled,
        })
