from apps.placement.pace import compute_pace
from apps.reports.services import build_report_pdf
from apps.school_admin.models import AuditLog, Section, generate_invite_code
from apps.summary.services import build_periods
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


def compute_student_pace(placement, logged_hours, last_14_hours, today):
    """Adapter calling apps.placement.pace.compute_pace for a student placement."""
    return compute_pace(
        required_hours=placement.required_hours,
        logged_hours=logged_hours,
        start_date=placement.start_date,
        end_date=placement.end_date,
        today=today,
        daily_hours=placement.daily_hours,
        working_days=placement.working_days,
        last_14_days_hours=last_14_hours,
    )


def create_section(coordinator, name, term):
    """Create a new Section owned by coordinator with an auto-generated invite code."""
    return Section.objects.create(
        coordinator=coordinator,
        name=name.strip(),
        term=term.strip(),
    )


def regenerate_section_code(section):
    """Replace a section's invite_code with a fresh unique code."""
    for _ in range(10):
        candidate = generate_invite_code()
        if not Section.objects.filter(invite_code=candidate).exists():
            section.invite_code = candidate
            section.save(update_fields=['invite_code'])
            return section.invite_code
    raise SectionJoinError('Could not generate a unique invite code. Please try again.')


def toggle_section_active(section):
    """Flip section.is_active and persist."""
    section.is_active = not section.is_active
    section.save(update_fields=['is_active'])
    return section.is_active


def record_audit(coordinator, action, student=None):
    """Write a coordinator audit entry without creating Report rows."""
    return AuditLog.objects.create(
        coordinator=coordinator,
        student=student,
        action=action,
    )


def build_student_weekly_summary(placement, today=None):
    """Adapter calling apps.summary.services.build_periods for a student's placement."""
    return build_periods(placement, 'WEEKLY', today=today)


def build_coordinator_report_pdf(student_user, placement):
    """
    Adapter calling apps.reports.services.build_report_pdf with only_approved=True
    and include_notes=False. Never creates a Report row.
    """
    return build_report_pdf(
        user=student_user,
        placement=placement,
        start=placement.start_date,
        end=placement.end_date,
        only_approved=True,
        include_notes=False,
    )

