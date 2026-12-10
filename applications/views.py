import os
import mimetypes
from datetime import date, datetime
from urllib.parse import quote, urlencode

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import candidate_only, operations_only
from applications.models import Application
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy
from candidates.resume import ResumeError, extract_text, parse_resume

User = get_user_model()


def clinic_only(request):
    if request.user.effective_role != User.Role.CLINIC:
        return Response(
            {'detail': 'This area belongs to clinics only.', 'code': 'role_not_allowed'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def parse_interview_date(value):
    if value in (None, ''):
        return None
    return date.fromisoformat(str(value))


def parse_interview_time(value):
    if value in (None, ''):
        return None
    return datetime.strptime(str(value)[:5], '%H:%M').time()


def application_payload(application, request=None):
    cv_url = ''
    if application.cv_file:
        path = reverse('application-cv-file', kwargs={'pk': application.id})
        cv_url = request.build_absolute_uri(path) if request else path
        token = getattr(getattr(request, 'auth', None), 'key', None) if request else None
        if token:
            cv_url = f'{cv_url}?access_token={quote(token)}'
    return {
        'id': application.id,
        'vacancy_id': application.vacancy_id,
        'vacancy_title': application.vacancy.title,
        'clinic': application.clinic.clinic_name,
        'clinic_id': application.clinic_id,
        'status': application.status,
        'applied': application.created_at.strftime('%d %b %Y'),
        'full_name': application.full_name,
        'email': application.email,
        'phone': application.phone,
        'specialty': application.specialty,
        'registration_number': application.registration_number,
        'experience_years': application.experience_years,
        'education': application.education,
        'skills': application.skills,
        'location': application.location,
        'summary': application.summary,
        'details_confirmed': application.details_confirmed,
        'cv_name': application.cv_name,
        'cv_url': cv_url,
        'shared_at': application.shared_at.strftime('%d %b %Y') if application.shared_at else '',
        'shared_by': (
            application.shared_by.get_full_name() or application.shared_by.username
            if application.shared_by else ''
        ),
        'interview_date': application.interview_date.isoformat() if application.interview_date else '',
        'interview_time': application.interview_time.strftime('%H:%M') if application.interview_time else '',
        'interview_note': application.interview_note,
        'scheduled': bool(application.interview_date and application.interview_time),
        'selection_status': application.selection_status,
    }


def snapshot_cv(application, profile):
    if not profile.resume:
        return
    name = profile.resume_name or os.path.basename(profile.resume.name)
    try:
        if not profile.resume.storage.exists(profile.resume.name):
            return
        profile.resume.open('rb')
        content = ContentFile(profile.resume.read(), name=os.path.basename(profile.resume.name))
        profile.resume.close()
    except (FileNotFoundError, OSError):
        return
    application.cv_file.save(name, content, save=False)
    application.cv_name = name
    application.cv_uploaded_at = profile.resume_uploaded_at or timezone.now()


class CandidateApplyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        denied = candidate_only(request)
        if denied:
            return denied

        Vacancy.objects.filter(
            status=Vacancy.Status.PUBLISHED,
            expiry_date__lt=timezone.localdate(),
        ).update(status=Vacancy.Status.CLOSED)

        vacancy = get_object_or_404(
            Vacancy.objects.select_related('clinic'),
            pk=pk,
            status=Vacancy.Status.PUBLISHED,
            clinic__is_verified=True,
        )
        profile = getattr(request.user, 'candidate_profile', None)
        if not profile:
            return Response(
                {'detail': 'Complete your profile before applying.', 'code': 'profile_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not profile.is_verified:
            return Response(
                {'detail': 'Your candidate profile must be verified before applying.', 'code': 'candidate_not_verified'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not profile.resume:
            return Response(
                {'detail': 'Upload your CV before applying.', 'code': 'resume_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not (profile.full_name and profile.phone and profile.specialty
                and profile.education and profile.details_confirmed):
            return Response(
                {'detail': 'Save and confirm your candidate details before applying.', 'code': 'profile_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = Application.objects.filter(vacancy=vacancy, candidate=request.user).first()
        if existing:
            return Response({**application_payload(existing, request), 'already_applied': True})

        application = Application(
            vacancy=vacancy,
            candidate=request.user,
            clinic=vacancy.clinic,
            full_name=profile.full_name or request.user.get_full_name() or request.user.username,
            email=request.user.email,
            phone=profile.phone,
            specialty=profile.specialty,
            registration_number=profile.registration_number,
            experience_years=profile.experience_years,
            education=profile.education,
            skills=profile.skills,
            location=profile.location,
            summary=profile.summary,
            details_confirmed=profile.details_confirmed,
        )
        snapshot_cv(application, profile)

        try:
            with transaction.atomic():
                application.save()
        except IntegrityError:
            existing = Application.objects.get(vacancy=vacancy, candidate=request.user)
            return Response({**application_payload(existing, request), 'already_applied': True})

        return Response({**application_payload(application, request), 'already_applied': False},
                        status=status.HTTP_201_CREATED)


class CandidateApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        rows = Application.objects.filter(candidate=request.user)
        scheduled = request.query_params.get('scheduled')
        if scheduled == 'true':
            rows = rows.filter(interview_date__isnull=False, interview_time__isnull=False)
        elif scheduled == 'false':
            rows = rows.exclude(interview_date__isnull=False, interview_time__isnull=False)
        return Response({'applications': [application_payload(item, request) for item in rows]})


class OperationsApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = operations_only(request)
        if denied:
            return denied
        rows = Application.objects.select_related('vacancy', 'clinic', 'shared_by')
        return Response({'applications': [application_payload(item, request) for item in rows]})


class OperationsApplicationShareView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        denied = operations_only(request)
        if denied:
            return denied
        application = get_object_or_404(Application, pk=pk)
        application.status = Application.Status.SHARED
        application.shared_by = request.user
        application.shared_at = timezone.now()
        application.save(update_fields=['status', 'shared_by', 'shared_at', 'updated_at'])
        return Response(application_payload(application, request))


class ClinicApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = clinic_only(request)
        if denied:
            return denied
        clinic = getattr(request.user, 'clinic_profile', None)
        if not clinic:
            return Response(
                {'detail': 'Clinic profile is missing.', 'code': 'clinic_profile_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rows = Application.objects.filter(
            clinic=clinic, status=Application.Status.SHARED
        ).select_related('vacancy', 'candidate')

        selection = request.query_params.get('selection')
        if selection in dict(Application.Selection.choices):
            rows = rows.filter(selection_status=selection)

        scheduled = request.query_params.get('scheduled')
        if scheduled == 'true':
            rows = rows.filter(interview_date__isnull=False, interview_time__isnull=False)
        elif scheduled == 'false':
            rows = rows.exclude(interview_date__isnull=False, interview_time__isnull=False)

        return Response({'applications': [application_payload(item, request) for item in rows]})


class ClinicApplicationUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        denied = clinic_only(request)
        if denied:
            return denied
        clinic = getattr(request.user, 'clinic_profile', None)
        if not clinic:
            return Response(
                {'detail': 'Clinic profile is missing.', 'code': 'clinic_profile_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        application = get_object_or_404(
            Application, pk=pk, clinic=clinic, status=Application.Status.SHARED
        )
        data = request.data
        fields = []

        if 'interview_date' in data:
            try:
                application.interview_date = parse_interview_date(data.get('interview_date'))
            except (TypeError, ValueError):
                return Response(
                    {'detail': 'Enter a valid interview date.', 'code': 'invalid_interview_date'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            fields.append('interview_date')

        if 'interview_time' in data:
            try:
                application.interview_time = parse_interview_time(data.get('interview_time'))
            except (TypeError, ValueError):
                return Response(
                    {'detail': 'Enter a valid interview time.', 'code': 'invalid_interview_time'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            fields.append('interview_time')

        if 'interview_note' in data:
            application.interview_note = str(data.get('interview_note') or '').strip()
            fields.append('interview_note')

        if 'selection_status' in data:
            selection = data.get('selection_status')
            if selection not in dict(Application.Selection.choices):
                return Response(
                    {'detail': 'Choose a valid selection status.', 'code': 'invalid_selection_status'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            application.selection_status = selection
            fields.append('selection_status')

        if 'interview_date' in fields or 'interview_time' in fields:
            if application.interview_date and application.interview_time:
                application.interview_scheduled_at = application.interview_scheduled_at or timezone.now()
            else:
                application.interview_scheduled_at = None
            fields.append('interview_scheduled_at')

        if fields:
            application.save(update_fields=list(dict.fromkeys([*fields, 'updated_at'])))
        return Response(application_payload(application, request))


class ApplicationCvFileView(APIView):
    """Stream an application CV through the app instead of exposing R2 URLs."""
    permission_classes = []

    def get(self, request, pk):
        application = Application.objects.select_related('candidate', 'clinic__user').filter(pk=pk).first()
        if application is None or not application.cv_file:
            return Response({'detail': 'Application CV not found.'}, status=status.HTTP_404_NOT_FOUND)
        access_token = request.query_params.get('access_token')
        if not request.user.is_authenticated:
            from rest_framework.authtoken.models import Token
            token = Token.objects.filter(key=access_token).select_related('user').first()
            if token is None:
                return Response({'detail': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)
            request.user = token.user
        allowed = (
            request.user.is_superuser or request.user.is_staff
            or request.user.id == getattr(application.candidate, 'id', None)
            or request.user.id == application.clinic.user_id
        )
        if not allowed:
            return Response({'detail': 'You do not have access to this CV.'}, status=status.HTTP_403_FORBIDDEN)
        application.cv_file.open('rb')
        content_type = mimetypes.guess_type(application.cv_name or application.cv_file.name)[0] or 'application/octet-stream'
        return FileResponse(application.cv_file, content_type=content_type, as_attachment=False, filename=application.cv_name or 'cv')


def vacancy_public_payload(vacancy):
    """Public-facing vacancy data for unauthenticated users."""
    return {
        'id': vacancy.id,
        'title': vacancy.title,
        'specialty': vacancy.specialty,
        'city': vacancy.city,
        'employment_type': vacancy.employment_type,
        'experience_years': vacancy.experience_years,
        'salary': vacancy.salary,
        'description': vacancy.description,
        'status': vacancy.status,
        'expiry_date': vacancy.expiry_date.isoformat() if vacancy.expiry_date else '',
        'clinic': vacancy.clinic.clinic_name,
        'clinic_id': vacancy.clinic_id,
    }


class PublicClinicVacanciesView(APIView):
    """Public endpoint to list published vacancies for a specific clinic (no auth required)."""
    permission_classes = [AllowAny]

    def get(self, request, clinic_id):
        Vacancy.objects.filter(
            status=Vacancy.Status.PUBLISHED,
            expiry_date__lt=timezone.localdate(),
        ).update(status=Vacancy.Status.CLOSED)
        clinic = get_object_or_404(ClinicProfile, pk=clinic_id)
        if not clinic.is_verified:
            return Response(
                {'detail': 'This clinic is not yet verified.', 'code': 'clinic_not_verified'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not clinic.qr_enabled:
            return Response(
                {'detail': 'This clinic has disabled direct applications.', 'code': 'qr_disabled'},
                status=status.HTTP_403_FORBIDDEN,
            )

        vacancies = Vacancy.objects.filter(
            clinic=clinic,
            status=Vacancy.Status.PUBLISHED
        ).order_by('-created_at')

        return Response({
            'clinic': {
                'id': clinic.id,
                'name': clinic.clinic_name,
                'city': clinic.city,
                'contact_name': clinic.contact_name,
                'phone': clinic.phone,
            },
            'vacancies': [vacancy_public_payload(v) for v in vacancies],
        })


class PublicResumeParseView(APIView):
    """Parse a CV for the QR application form without creating an account."""
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get('resume')
        if uploaded is None:
            return Response(
                {'detail': 'Choose a resume to upload.', 'code': 'resume_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            parsed = parse_resume(extract_text(uploaded))
        except ResumeError as exc:
            return Response({'detail': exc.message, 'code': exc.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'suggestions': parsed['suggestions'],
            'found': parsed['found'],
            'resume_name': uploaded.name[:200],
        })


class PublicApplyView(APIView):
    """Public endpoint to apply to a vacancy without authentication."""
    permission_classes = [AllowAny]

    def post(self, request, vacancy_id):
        Vacancy.objects.filter(
            status=Vacancy.Status.PUBLISHED,
            expiry_date__lt=timezone.localdate(),
        ).update(status=Vacancy.Status.CLOSED)
        vacancy = get_object_or_404(
            Vacancy.objects.select_related('clinic'),
            pk=vacancy_id,
            status=Vacancy.Status.PUBLISHED,
            clinic__is_verified=True,
        )

        data = request.data
        required_fields = ['full_name', 'email', 'phone']
        for field in required_fields:
            if not data.get(field):
                return Response(
                    {'detail': f'{field.replace("_", " ").title()} is required.', 'code': f'{field}_required'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Check if application already exists for this email and vacancy
        existing = Application.objects.filter(vacancy=vacancy, email=data['email']).first()
        if existing:
            return Response(
                {'detail': 'An application with this email already exists for this vacancy.', 'code': 'already_applied'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            experience_years = int(data.get('experience_years', 0) or 0)
        except (TypeError, ValueError):
            return Response(
                {'detail': 'Experience must be a whole number.', 'code': 'invalid_experience_years'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not 0 <= experience_years <= 50:
            return Response(
                {'detail': 'Experience must be between 0 and 50 years.', 'code': 'invalid_experience_years'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        application = Application(
            vacancy=vacancy,
            candidate=None,  # No user account
            clinic=vacancy.clinic,
            full_name=data['full_name'].strip(),
            email=data['email'].strip().lower(),
            phone=data['phone'].strip(),
            specialty=data.get('specialty', '').strip(),
            registration_number=data.get('registration_number', '').strip(),
            experience_years=experience_years,
            education=data.get('education', '').strip(),
            skills=data.get('skills', '').strip(),
            location=data.get('location', '').strip(),
            summary=data.get('summary', '').strip(),
            details_confirmed=True,  # Public applications are auto-confirmed
        )

        # Handle CV file upload
        cv_file = request.FILES.get('cv_file')
        if cv_file:
            application.cv_file.save(cv_file.name, cv_file, save=False)
            application.cv_name = cv_file.name[:200]
            application.cv_uploaded_at = timezone.now()

        try:
            with transaction.atomic():
                application.save()
        except IntegrityError:
            return Response(
                {'detail': 'An application with this email already exists for this vacancy.', 'code': 'already_applied'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            'success': True,
            'message': 'Application submitted successfully! The clinic will review your profile and contact you if shortlisted.',
            'application_id': application.id,
        }, status=status.HTTP_201_CREATED)
