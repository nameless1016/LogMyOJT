from apps.school_admin.models import Section
from apps.user_profile.models import Profile


class SectionJoinError(Exception):
    """Raised when joining, leaving, or updating sharing for a section fails."""


def set_coordinator_role(user, is_coord=True):
    """Promote or demote a user's profile role between 'coordinator' and 'student'."""
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = 'coordinator' if is_coord else 'student'
    profile.save(update_fields=['role'])
    return profile


def join_section(profile, invite_code, consent=False):
    """
    Enroll a student profile into an active Section using its invite code.
    Requires explicit consent=True and blocks coordinators.
    """
    if profile.role == 'coordinator':
        raise SectionJoinError('Coordinator accounts cannot join a section as a student.')

    if not consent:
        raise SectionJoinError('You must agree to share your progress with your coordinator to join.')

    code = (invite_code or '').strip().upper()
    if not code:
        raise SectionJoinError('Invalid code')

    section = Section.objects.filter(invite_code=code, is_active=True).first()
    if section is None:
        raise SectionJoinError('Invalid code')

    profile.section = section
    profile.share_with_school = True
    profile.save(update_fields=['section', 'share_with_school'])
    return section


def leave_section(profile):
    """Remove the student from their section and revoke school sharing consent."""
    if profile.role == 'coordinator':
        raise SectionJoinError('Coordinator accounts cannot leave a student section.')

    profile.section = None
    profile.share_with_school = False
    profile.save(update_fields=['section', 'share_with_school'])


def set_sharing(profile, enabled):
    """Toggle share_with_school for a student currently enrolled in a section."""
    if profile.role == 'coordinator':
        raise SectionJoinError('Coordinator accounts cannot change student sharing.')

    if profile.section is None:
        raise SectionJoinError('You are not currently in a section.')

    profile.share_with_school = bool(enabled)
    profile.save(update_fields=['share_with_school'])
    return profile.share_with_school
