"""Role guards for the AURUM API."""
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.response import Response

User = get_user_model()


def candidate_only(request):
    if request.user.effective_role != User.Role.CANDIDATE:
        return Response(
            {'detail': 'This profile belongs to candidates only.', 'code': 'role_not_allowed'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def operations_only(request):
    if request.user.effective_role != User.Role.OPERATIONS or not request.user.is_staff:
        return Response(
            {'detail': 'This area belongs to AURUM operations.', 'code': 'role_not_allowed'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None
