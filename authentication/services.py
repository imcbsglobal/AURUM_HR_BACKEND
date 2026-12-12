"""Response shaping and profile helpers shared across the role apps."""
from clinics.models import ClinicProfile
from candidates.models import CandidateProfile
from authentication.models import VerificationSettings


def apply_verification_mode(user):
    """Apply the configured verification mode when an account is created or logs in."""
    role = user.effective_role
    if role == user.Role.CLINIC:
        mode = VerificationSettings.objects.first()
        if not mode or mode.clinic_verification_mode != VerificationSettings.Mode.AUTOMATIC:
            return
        profile = getattr(user, 'clinic_profile', None)
        if profile:
            profile.verification_status = ClinicProfile.Verification.VERIFIED
            profile.is_verified = True
            profile.rejection_reason = ''
            profile.save(update_fields=['verification_status', 'is_verified', 'rejection_reason'])
    elif role == user.Role.CANDIDATE:
        mode = VerificationSettings.objects.first()
        if not mode or mode.candidate_verification_mode != VerificationSettings.Mode.AUTOMATIC:
            return
        profile = getattr(user, 'candidate_profile', None)
        if profile:
            profile.verification_status = CandidateProfile.Verification.VERIFIED
            profile.is_verified = True
            profile.save(update_fields=['verification_status', 'is_verified'])


def profile_payload(user):
    if hasattr(user, 'clinic_profile'):
        profile = user.clinic_profile
        return {
            'id': profile.id,
            'clinic_name': profile.clinic_name,
            'contact_name': profile.contact_name,
            'phone': profile.phone,
            'city': profile.city,
            'address': profile.address,
            'licence_number': profile.licence_number,
            'documents_count': profile.documents.count(),
            'is_verified': profile.is_verified,
            'verification_status': profile.verification_status,
            'rejection_reason': profile.rejection_reason,
        }
    if hasattr(user, 'candidate_profile'):
        profile = user.candidate_profile
        return {
            'id': profile.id,
            'email': user.email,
            'full_name': profile.full_name,
            'phone': profile.phone,
            'specialty': profile.specialty,
            'experience_years': profile.experience_years,
            'education': profile.education,
            'skills': profile.skills,
            'location': profile.location,
            'summary': profile.summary,
            'resume_name': profile.resume_name,
            'resume_uploaded_at': profile.resume_uploaded_at,
            'resume_url': f'/api/operations/candidates/{user.id}/resume/' if profile.resume else '',
            'resume_suggestions': profile.resume_suggestions,
            'details_confirmed': profile.details_confirmed,
            'is_complete': bool(profile.full_name and profile.phone and profile.specialty
                                and profile.education and profile.details_confirmed),
            'is_verified': profile.is_verified,
            'verification_status': (
                'Verified' if profile.is_verified and profile.verification_status == CandidateProfile.Verification.PENDING
                else profile.verification_status
            ),
        }
    return None


def user_payload(user):
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'name': user.display_name,
        'role': user.effective_role,
        'label': user.role_label,
        'profile': profile_payload(user),
        'avatar_url': user.avatar_url,
        'email_verified': user.email_verified,
        'is_staff': user.is_staff,
        'is_superuser': user.is_superuser,
        'last_login': user.last_login.isoformat() if user.last_login else None,
    }


def auth_payload(user, token, credentials=None):
    payload = {'token': token.key, 'user': user_payload(user)}
    if credentials:
        payload['credentials'] = credentials
    return payload


def split_name(payload):
    given = (payload.get('given_name') or '').strip()
    family = (payload.get('family_name') or '').strip()
    if given or family:
        return given, family
    first, _, last = (payload.get('name') or '').strip().partition(' ')
    return first, last


def ensure_profile(user, role, name=''):
    if role == user.Role.CLINIC:
        ClinicProfile.objects.get_or_create(
            user=user,
            defaults={'clinic_name': '', 'contact_name': name},
        )
    else:
        CandidateProfile.objects.get_or_create(
            user=user,
            defaults={'full_name': name or user.display_name},
        )
