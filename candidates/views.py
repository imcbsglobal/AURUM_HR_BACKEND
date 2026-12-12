"""Candidate self-service profile and operations candidate directory."""
import logging
import mimetypes
import re
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import FileResponse
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import candidate_only, operations_only
from authentication.services import apply_verification_mode
from authentication.services import ensure_profile, profile_payload
from authentication.validation import InputError, input_data, invalid_input, read_text
from clinics.vacancies.models import Vacancy
from clinics.vacancies.views import vacancy_payload
from candidates.models import CandidateProfile, SavedJob
from candidates.resume import ResumeError, extract_text, parse_resume

logger = logging.getLogger(__name__)

User = get_user_model()


def candidate_resume_url(user, request):
    path = reverse('candidate-resume-file', kwargs={'user_id': user.id})
    token = getattr(getattr(request, 'auth', None), 'key', None)
    return request.build_absolute_uri(path) + (f'?access_token={quote(token)}' if token else '')


def candidate_directory_payload(user, request=None):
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
        'status': (
            'Verified' if profile.is_verified and profile.verification_status == CandidateProfile.Verification.PENDING
            else profile.verification_status
        ),
        'joined': profile.created_at.strftime('%d %b %Y'),
        'operations_managed': profile.operations_managed,
        'details_confirmed': profile.details_confirmed,
        'resume_name': profile.resume_name,
        'resume_url': candidate_resume_url(user, request) if profile.resume and request else '',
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


class CandidateResumeFileView(APIView):
    """Stream a candidate CV through the app instead of exposing storage URLs."""
    permission_classes = []

    def get(self, request, user_id):
        user = User.objects.filter(id=user_id, role=User.Role.CANDIDATE).select_related('candidate_profile').first()
        if user is None:
            return Response({'detail': 'Candidate not found.'}, status=status.HTTP_404_NOT_FOUND)
        access_token = request.query_params.get('access_token')
        if not request.user.is_authenticated:
            from rest_framework.authtoken.models import Token
            token = Token.objects.filter(key=access_token).select_related('user').first()
            if token is None:
                return Response({'detail': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)
            request.user = token.user
        if not (request.user.is_superuser or request.user.is_staff or request.user.id == user.id):
            return Response({'detail': 'You do not have access to this CV.'}, status=status.HTTP_403_FORBIDDEN)
        profile = user.candidate_profile
        if not profile.resume:
            return Response({'detail': 'Resume not found.'}, status=status.HTTP_404_NOT_FOUND)
        profile.resume.open('rb')
        content_type = mimetypes.guess_type(profile.resume_name or profile.resume.name)[0] or 'application/octet-stream'
        return FileResponse(profile.resume, content_type=content_type, as_attachment=False, filename=profile.resume_name or 'resume')


class CandidateSavedJobsView(APIView):
    permission_classes = [IsAuthenticated]

    def _deny(self, request):
        return candidate_only(request)

    def get(self, request):
        denied = self._deny(request)
        if denied:
            return denied
        saved_jobs = (
            SavedJob.objects.filter(
                candidate=request.user,
                vacancy__status=Vacancy.Status.PUBLISHED,
                vacancy__clinic__is_verified=True,
            )
            .select_related('vacancy__clinic')
        )
        return Response({
            'vacancies': [vacancy_payload(item.vacancy) for item in saved_jobs],
            'saved_ids': [item.vacancy_id for item in saved_jobs],
        })

    def post(self, request):
        denied = self._deny(request)
        if denied:
            return denied
        data = input_data(request)
        try:
            vacancy_id = int(data.get('vacancy_id'))
        except (TypeError, ValueError):
            return invalid_input(InputError('Choose a valid job to save.', 'vacancy_id'))

        vacancy = (
            Vacancy.objects.filter(
                pk=vacancy_id,
                status=Vacancy.Status.PUBLISHED,
                clinic__is_verified=True,
            )
            .select_related('clinic')
            .first()
        )
        if vacancy is None:
            return Response(
                {'detail': 'This job is no longer available.', 'code': 'vacancy_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        saved_job, _ = SavedJob.objects.get_or_create(candidate=request.user, vacancy=vacancy)
        return Response({'saved': True, 'vacancy': vacancy_payload(saved_job.vacancy)})


class CandidateSavedJobDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, vacancy_id):
        denied = candidate_only(request)
        if denied:
            return denied
        SavedJob.objects.filter(candidate=request.user, vacancy_id=vacancy_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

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
            if (payload := candidate_directory_payload(user, request)) is not None
        ]
        return Response({'candidates': candidates})

    def patch(self, request, user_id):
        denied = operations_only(request)
        if denied:
            return denied
        profile = CandidateProfile.objects.filter(
            user_id=user_id,
            user__role=User.Role.CANDIDATE,
            user__is_staff=False,
            user__is_superuser=False,
        ).select_related('user').first()
        if profile is None:
            return Response({'detail': 'Candidate not found.'}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        next_status = data.get('status')
        if next_status is not None and next_status not in ('Pending', 'Verified', 'Rejected'):
            return Response(
                {'detail': 'Status must be Pending, Verified, or Rejected.', 'code': 'invalid_status'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        editable_fields = {
            'full_name', 'phone', 'specialty', 'registration_number',
            'location', 'education', 'skills', 'summary', 'experience_years', 'password',
        }
        if not profile.operations_managed and editable_fields.intersection(data):
            return Response({'detail': 'Only manually created candidate accounts can be edited.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        fields = []
        user_fields = []
        password = str(data.get('password') or '').strip()
        if password:
            if len(password) < 8:
                return invalid_input(InputError('Password must be at least 8 characters.', 'password'))
            profile.user.set_password(password)
            user_fields.append('password')
        for field, max_length in {
            'full_name': 120, 'phone': 24, 'specialty': 80, 'registration_number': 60,
            'location': 120, 'education': 5000, 'skills': 5000, 'summary': 5000,
        }.items():
            if field in data:
                setattr(profile, field, read_text(data, field, required=field == 'full_name', max_length=max_length))
                fields.append(field)
        if 'experience_years' in data:
            try:
                profile.experience_years = int(data.get('experience_years') or 0)
            except (TypeError, ValueError):
                return invalid_input(InputError('Experience must be a whole number.', 'experience_years'))
            if not 0 <= profile.experience_years <= 50:
                return invalid_input(InputError('Experience must be between 0 and 50 years.', 'experience_years'))
            fields.append('experience_years')
        if next_status is not None:
            profile.is_verified = next_status == 'Verified'
            profile.verification_status = next_status
            fields.extend(['is_verified', 'verification_status'])
        if fields:
            profile.save(update_fields=list(dict.fromkeys(fields)))
        if user_fields:
            profile.user.save(update_fields=user_fields)
        return Response(candidate_directory_payload(profile.user, request))

    def delete(self, request, user_id):
        denied = operations_only(request)
        if denied:
            return denied
        user = User.objects.filter(
            id=user_id, role=User.Role.CANDIDATE, is_staff=False, is_superuser=False
        ).first()
        if user is None:
            return Response({'detail': 'Candidate not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not getattr(user, 'candidate_profile', None) or not user.candidate_profile.operations_managed:
            return Response({'detail': 'Only manually created candidate accounts can be deleted.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request):
        denied = operations_only(request)
        if denied:
            return denied

        data = request.data or {}
        try:
            full_name = read_text(data, 'full_name', required=True, max_length=120)
            email = read_text(data, 'email', max_length=254).lower()
            password = read_text(data, 'password', max_length=128)
            phone = read_text(data, 'phone', required=False, max_length=24)
            specialty = read_text(data, 'specialty', required=False, max_length=80)
            location = read_text(data, 'location', required=False, max_length=120)
            education = read_text(data, 'education', required=False, max_length=5000)
            skills = read_text(data, 'skills', required=False, max_length=5000)
        except InputError as exc:
            return invalid_input(exc)

        if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email):
            return invalid_input(InputError('Enter a valid email address.', 'email'))
        if len(password) < 8:
            return invalid_input(InputError('Password must be at least 8 characters.', 'password'))
        if User.objects.filter(email__iexact=email).exists():
            return invalid_input(InputError('That email is already registered.', 'email', 'email_taken'))

        if len(email) > 150:
            return invalid_input(InputError('Email address must be 150 characters or fewer.', 'email'))
        # Manual candidate accounts use the complete email as their username
        # so the displayed credentials match the login identifier exactly.
        username = email

        first_name, _, last_name = full_name.partition(' ')
        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=User.Role.CANDIDATE,
                first_name=first_name,
                last_name=last_name,
                email_verified=False,
            )
            CandidateProfile.objects.create(
                user=user,
                full_name=full_name,
                phone=phone,
                specialty=specialty,
                location=location,
                education=education,
                skills=skills,
                operations_managed=True,
            )
            apply_verification_mode(user)

        return Response(candidate_directory_payload(user, request), status=status.HTTP_201_CREATED)
