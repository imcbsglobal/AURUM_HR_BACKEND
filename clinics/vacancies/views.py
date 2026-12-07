"""Vacancy API views for clinics, candidates and operations."""
from datetime import date

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import operations_only
from authentication.services import ensure_profile
from authentication.validation import InputError, input_data, invalid_input, read_text
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

User = get_user_model()


def close_expired_vacancies():
    Vacancy.objects.filter(
        status=Vacancy.Status.PUBLISHED,
        expiry_date__lt=timezone.localdate(),
    ).update(status=Vacancy.Status.CLOSED)


def clinic_only(request):
    if request.user.effective_role != User.Role.CLINIC:
        return Response(
            {'detail': 'This area belongs to clinics only.', 'code': 'role_not_allowed'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def candidate_only(request):
    if request.user.effective_role != User.Role.CANDIDATE:
        return Response(
            {'detail': 'This area belongs to candidates only.', 'code': 'role_not_allowed'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def vacancy_payload(vacancy):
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
        'posted': vacancy.created_at.strftime('%d %b %Y'),
        'created_at': vacancy.created_at,
        'updated_at': vacancy.updated_at,
    }


def parse_vacancy(data, instance=None, *, clinic_verified=True):
    def value(field):
        if field in data:
            return data.get(field)
        return getattr(instance, field, '') if instance else ''

    title = read_text({'title': value('title')}, 'title', max_length=140)
    specialty = read_text({'specialty': value('specialty')}, 'specialty', max_length=80)
    city = read_text({'city': value('city')}, 'city', max_length=80)
    salary = read_text({'salary': value('salary')}, 'salary', required=False, max_length=120)
    description = read_text(
        {'description': value('description')}, 'description', required=False, max_length=5000
    )
    expiry_date_value = value('expiry_date')
    if not expiry_date_value:
        raise InputError('Choose an expiry date.', 'expiry_date')
    try:
        expiry_date = date.fromisoformat(str(expiry_date_value))
    except (TypeError, ValueError):
        raise InputError('Choose a valid expiry date.', 'expiry_date')
    if expiry_date < timezone.localdate():
        raise InputError('Expiry date cannot be in the past.', 'expiry_date')

    employment_type = value('employment_type') or Vacancy.EmploymentType.FULL_TIME
    if employment_type not in Vacancy.EmploymentType.values:
        raise InputError('Choose a valid employment type.', 'employment_type')

    raw_years = value('experience_years') or 0
    try:
        years = int(raw_years)
    except (TypeError, ValueError):
        raise InputError('Experience must be a whole number.', 'experience_years')
    if not 0 <= years <= 50:
        raise InputError('Experience must be between 0 and 50 years.', 'experience_years')

    chosen_status = value('status') or Vacancy.Status.DRAFT
    if chosen_status not in Vacancy.Status.values:
        raise InputError('Choose a valid vacancy status.', 'status')
    if chosen_status == Vacancy.Status.PUBLISHED and not clinic_verified:
        raise InputError(
            'Your clinic is not verified by AURUM. You can save drafts, but job details will not be visible to candidates until verified.',
            'status',
        )

    return {
        'title': title,
        'specialty': specialty,
        'city': city,
        'employment_type': employment_type,
        'experience_years': years,
        'salary': salary,
        'description': description,
        'status': chosen_status,
        'expiry_date': expiry_date,
    }


class ClinicVacancyListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = clinic_only(request)
        if denied:
            return denied
        ensure_profile(request.user, User.Role.CLINIC, request.user.display_name)
        profile = getattr(request.user, 'clinic_profile', None)
        if profile is None:
            return Response({'vacancies': []})
        close_expired_vacancies()
        vacancies = Vacancy.objects.filter(clinic=profile)
        return Response({'vacancies': [vacancy_payload(item) for item in vacancies]})

    def post(self, request):
        denied = clinic_only(request)
        if denied:
            return denied
        ensure_profile(request.user, User.Role.CLINIC, request.user.display_name)
        profile = getattr(request.user, 'clinic_profile', None)
        if profile is None:
            return Response(
                {'detail': 'Complete your clinic profile first.', 'code': 'profile_missing'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            values = parse_vacancy(input_data(request), clinic_verified=bool(profile.is_verified))
        except InputError as exc:
            return invalid_input(exc)
        vacancy = Vacancy.objects.create(clinic=profile, **values)
        return Response(vacancy_payload(vacancy), status=status.HTTP_201_CREATED)


class ClinicVacancyDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, pk):
        denied = clinic_only(request)
        if denied:
            return None, denied
        vacancy = Vacancy.objects.filter(pk=pk).select_related('clinic').first()
        if vacancy is None:
            return None, Response(
                {'detail': 'Vacancy not found.', 'code': 'not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if vacancy.clinic.user_id != request.user.id:
            return None, Response(
                {'detail': 'This vacancy belongs to another clinic.', 'code': 'not_allowed'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if vacancy.status == Vacancy.Status.PUBLISHED and vacancy.expiry_date and vacancy.expiry_date < timezone.localdate():
            vacancy.status = Vacancy.Status.CLOSED
            vacancy.save(update_fields=['status', 'updated_at'])
        return vacancy, None

    def get(self, request, pk):
        vacancy, denied = self.get_object(request, pk)
        if denied:
            return denied
        return Response(vacancy_payload(vacancy))

    def put(self, request, pk):
        vacancy, denied = self.get_object(request, pk)
        if denied:
            return denied
        try:
            values = parse_vacancy(
                input_data(request),
                instance=vacancy,
                clinic_verified=bool(vacancy.clinic.is_verified),
            )
        except InputError as exc:
            return invalid_input(exc)
        for field, value in values.items():
            setattr(vacancy, field, value)
        vacancy.save()
        return Response(vacancy_payload(vacancy))

    def delete(self, request, pk):
        vacancy, denied = self.get_object(request, pk)
        if denied:
            return denied
        vacancy.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CandidateVacancyListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = candidate_only(request)
        if denied:
            return denied
        close_expired_vacancies()
        queryset = (
            Vacancy.objects.filter(status=Vacancy.Status.PUBLISHED, clinic__is_verified=True)
            .select_related('clinic')
        )
        city = request.query_params.get('city')
        specialty = request.query_params.get('specialty')
        if city:
            queryset = queryset.filter(city__iexact=city)
        if specialty:
            queryset = queryset.filter(specialty__iexact=specialty)
        return Response({'vacancies': [vacancy_payload(item) for item in queryset]})


class OperationsVacancyListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = operations_only(request)
        if denied:
            return denied
        close_expired_vacancies()
        queryset = Vacancy.objects.all().select_related('clinic')
        return Response({'vacancies': [vacancy_payload(item) for item in queryset]})
