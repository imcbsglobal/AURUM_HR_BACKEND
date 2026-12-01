import os
from datetime import date, datetime

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import candidate_only, operations_only
from applications.models import Application
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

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


def application_payload(application):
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
        'cv_url': application.cv_file.url if application.cv_file else '',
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
    profile.resume.open('rb')
    content = ContentFile(profile.resume.read(), name=os.path.basename(profile.resume.name))
    profile.resume.close()
    application.cv_file.save(name, content, save=False)
    application.cv_name = name
    application.cv_uploaded_at = profile.resume_uploaded_at or timezone.now()


class CandidateApplyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        denied = candidate_only(request)
        if denied:
            return denied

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

        existing = Application.objects.filter(vacancy=vacancy, candidate=request.user).first()
        if existing:
            return Response({**application_payload(existing), 'already_applied': True})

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
            return Response({**application_payload(existing), 'already_applied': True})

        return Response({**application_payload(application), 'already_applied': False},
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
        return Response({'applications': [application_payload(item) for item in rows]})


class OperationsApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = operations_only(request)
        if denied:
            return denied
        rows = Application.objects.select_related('vacancy', 'clinic', 'shared_by')
        return Response({'applications': [application_payload(item) for item in rows]})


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
        return Response(application_payload(application))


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

        return Response({'applications': [application_payload(item) for item in rows]})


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
        return Response(application_payload(application))
