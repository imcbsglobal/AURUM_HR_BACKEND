"""Clinic operations directory."""
from django.contrib.auth import get_user_model
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import operations_only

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
