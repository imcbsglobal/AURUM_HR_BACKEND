from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .services import fetch_license_status


@api_view(['GET'])
@permission_classes([AllowAny])
def status(request):
    return Response(fetch_license_status())

