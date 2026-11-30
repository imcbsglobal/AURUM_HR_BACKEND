"""Candidate self-service profile and operations candidate directory."""
import logging

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import candidate_only, operations_only
from authentication.services import ensure_profile, profile_payload
from authentication.validation import InputError, input_data, invalid_input, read_text
from candidates.models import CandidateProfile
from candidates.resume import ResumeError, extract_text, parse_resume

logger = logging.getLogger(__name__)

User = get_user_model()


def candidate_directory_payload(user):
    profile = getattr(user, 'candidate_profile', None)
    if profile is None:
        return None
    return {
        'id': user.id,
        'name': profile.full_name or user.display_name,
        'email': user.email,
        'specialty': profile.specialty or 'Not specified',
        'location': profile.location or '—',
        'phone': profile.phone or '—',
        'experience': profile.experience_years,
        'education': profile.education,
        'skills': profile.skills,
        'summary': profile.summary,
        'status': 'Verified' if profile.is_verified else 'Pending',
        'joined': profile.created_at.strftime('%d %b %Y'),
        'details_confirmed': profile.details_confirmed,
        'resume_name': profile.resume_name,
        'resume_url': profile.resume.url if profile.resume else '',
    }


class CandidateProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        ensure_profile(request.user, User.Role.CANDIDATE, request.user.display_name)
        return Response(profile_payload(request.user))

    def put(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        ensure_profile(request.user, User.Role.CANDIDATE, request.user.display_name)
        profile = request.user.candidate_profile
        data = input_data(request)

        text_fields = {
            'full_name': 120, 'phone': 24, 'specialty': 80, 'registration_number': 60,
            'location': 120, 'education': 2000, 'skills': 2000, 'summary': 2000,
        }
        try:
            for field, max_length in text_fields.items():
                if field not in data:
                    continue
                value = read_text(data, field, required=field == 'full_name', max_length=max_length)
                setattr(profile, field, value)
        except InputError as exc:
            return invalid_input(exc)

        if 'experience_years' in data:
            raw = data.get('experience_years')
            try:
                years = int(raw)
            except (TypeError, ValueError):
                return invalid_input(InputError('Experience must be a whole number.', 'experience_years'))
            if not 0 <= years <= 50:
                return invalid_input(InputError('Experience must be between 0 and 50 years.', 'experience_years'))
            profile.experience_years = years

        confirmed = data.get('details_confirmed', True)
        if not isinstance(confirmed, bool):
            return invalid_input(InputError('Confirmation must be true or false.', 'details_confirmed'))
        profile.details_confirmed = confirmed

        full_name = profile.full_name.strip()
        first, _, last = full_name.partition(' ')
        if first and (request.user.first_name != first or request.user.last_name != last):
            request.user.first_name = first
            request.user.last_name = last
            request.user.save(update_fields=['first_name', 'last_name'])

        profile.save()
        logger.info('Candidate profile saved: %s', request.user.username)
        return Response(profile_payload(request.user))


class CandidateResumeView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        ensure_profile(request.user, User.Role.CANDIDATE, request.user.display_name)
        profile = request.user.candidate_profile
        if not profile.resume:
            return Response(
                {'detail': 'Upload a resume first.', 'code': 'no_resume'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        profile.resume.open('rb')
        try:
            parsed = parse_resume(extract_text(profile.resume), request.user)
        except ResumeError as exc:
            return Response({'detail': exc.message, 'code': exc.code}, status=status.HTTP_400_BAD_REQUEST)
        finally:
            profile.resume.close()

        profile.resume_suggestions = parsed['suggestions']
        profile.details_confirmed = False
        profile.save(update_fields=['resume_suggestions', 'details_confirmed'])
        return Response({
            'suggestions': parsed['suggestions'],
            'found': parsed['found'],
            'resume_name': profile.resume_name,
            'profile': profile_payload(request.user),
        })

    def post(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        uploaded = request.FILES.get('resume')
        if uploaded is None:
            return invalid_input(InputError('Choose a resume to upload.', 'resume'))

        try:
            text = extract_text(uploaded)
            parsed = parse_resume(text, request.user)
        except ResumeError as exc:
            return Response({'detail': exc.message, 'code': exc.code}, status=status.HTTP_400_BAD_REQUEST)

        ensure_profile(request.user, User.Role.CANDIDATE, request.user.display_name)
        profile = request.user.candidate_profile
        uploaded.seek(0)
        profile.resume.save(uploaded.name, uploaded, save=False)
        profile.resume_name = uploaded.name[:200]
        profile.resume_uploaded_at = timezone.now()
        profile.resume_suggestions = parsed['suggestions']
        profile.details_confirmed = False
        profile.save()

        return Response({
            'suggestions': parsed['suggestions'],
            'found': parsed['found'],
            'resume_name': profile.resume_name,
            'resume_uploaded_at': profile.resume_uploaded_at,
            'profile': profile_payload(request.user),
        })


class OperationsCandidatesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = operations_only(request)
        if denied:
            return denied

        users = (
            User.objects.filter(role=User.Role.CANDIDATE, is_staff=False, is_superuser=False)
            .select_related('candidate_profile')
        )
        candidates = [
            payload for user in users
            if (payload := candidate_directory_payload(user)) is not None
        ]
        return Response({'candidates': candidates})
