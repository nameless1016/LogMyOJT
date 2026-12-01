import datetime
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Max, Q, Sum
from django.utils import timezone

from apps.placement.models import OJTPlacement
from apps.placement.services import get_active_placement
from apps.time_log.models import SupervisorVerification, TimeLog
from apps.time_log.selectors import last_14_days_hours_for_placement, totals_for_placement
from apps.user_profile.models import Profile
from .models import AuditLog, Section
from .services import build_student_weekly_summary, compute_student_pace


def students_visible_to(coordinator):
    """
    Single source of truth for coordinator visibility:
    Profile rows where section__coordinator == coordinator AND share_with_school == True.
    """
    return (
        Profile.objects
        .select_related('user', 'section')
        .filter(
            section__coordinator=coordinator,
            share_with_school=True,
        )
        .order_by('user__last_name', 'user__first_name', 'user__username')
    )


def sections_for_coordinator(coordinator):
    """Return coordinator's sections annotated with consenting student count."""
    return (
        Section.objects
        .filter(coordinator=coordinator)
        .annotate(
            student_count=Count(
                'students',
                filter=Q(students__share_with_school=True),
            )
        )
        .order_by('-is_active', '-created_at', 'name')
    )


def roster(coordinator, section=None, query=None, status=None, sort='name', today=None):
    """
    Return plain-dict roster rows for visible students in a constant number of queries.
    Never exposes student emails or photos.
    """
    today = today or timezone.localdate()
    now = timezone.now()

    qs = students_visible_to(coordinator)
    if section is not None:
        qs = qs.filter(section=section)

    profiles = list(qs)
    if not profiles:
        return []

    user_ids = [p.user_id for p in profiles]

    # Active placement per user (latest by created_at)
    active_placements = {}
    for pl in OJTPlacement.objects.filter(user_id__in=user_ids).order_by('user_id', '-created_at'):
        if pl.user_id not in active_placements:
            active_placements[pl.user_id] = pl

    placement_ids = [pl.pk for pl in active_placements.values()]

    log_agg_by_placement = {}
    ver_count_by_placement = {}

    if placement_ids:
        closed = Q(time_out__isnull=False)
        recent_start = today - timedelta(days=13)
        agg_rows = (
            TimeLog.objects
            .filter(placement_id__in=placement_ids)
            .values('placement_id')
            .annotate(
                logged_total=Sum('hours_computed', filter=closed),
                approved_total=Sum('hours_computed', filter=closed & Q(status='approved')),
                last_log_date=Max('log_date'),
                last_14_hours=Sum(
                    'hours_computed',
                    filter=closed & Q(log_date__gte=recent_start, log_date__lte=today),
                ),
            )
        )
        for row in agg_rows:
            log_agg_by_placement[row['placement_id']] = row

        ver_rows = (
            SupervisorVerification.objects
            .filter(
                time_log__placement_id__in=placement_ids,
                decision='pending',
            )
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .values('time_log__placement_id')
            .annotate(pending_count=Count('id'))
        )
        for row in ver_rows:
            ver_count_by_placement[row['time_log__placement_id']] = row['pending_count']

    inactive_cutoff = today - timedelta(days=7)
    search_term = (query or '').strip().lower()

    rows = []
    for profile in profiles:
        user = profile.user
        full_name = profile.full_name.strip() or user.get_full_name().strip() or user.username
        placement = active_placements.get(user.pk)

        if placement:
            agg = log_agg_by_placement.get(placement.pk, {})
            logged_hours = agg.get('logged_total') or Decimal('0.00')
            approved_hours = agg.get('approved_total') or Decimal('0.00')
            last_log_date = agg.get('last_log_date')
            last_14_hours = agg.get('last_14_hours') or Decimal('0.00')
            required_hours = placement.required_hours
            pace = compute_student_pace(placement, logged_hours, last_14_hours, today)
            percent = min(Decimal('100.0'), pace['percent'])
            pace_status = pace['status']
            company_name = placement.company_name
            supervisor_name = placement.supervisor_name
            pending_verifications = ver_count_by_placement.get(placement.pk, 0)
        else:
            logged_hours = Decimal('0.00')
            approved_hours = Decimal('0.00')
            required_hours = Decimal('0.00')
            percent = Decimal('0.0')
            pace_status = 'no_placement'
            company_name = 'No placement'
            supervisor_name = '—'
            pending_verifications = 0
            last_log_date = None

        is_inactive = (last_log_date is None) or (last_log_date < inactive_cutoff)

        row = {
            'profile_id': profile.pk,
            'full_name': full_name,
            'student_id': profile.student_id or '—',
            'course': profile.course or '—',
            'section_id': profile.section_id,
            'section_name': profile.section.name if profile.section else '—',
            'company': company_name,
            'supervisor_name': supervisor_name,
            'logged_hours': logged_hours,
            'approved_hours': approved_hours,
            'required_hours': required_hours,
            'percent': percent,
            'pace_status': pace_status,
            'pending_verifications': pending_verifications,
            'last_log_date': last_log_date,
            'is_inactive': is_inactive,
        }

        if search_term:
            haystack = f"{full_name} {profile.student_id} {company_name}".lower()
            if search_term not in haystack:
                continue

        if status == 'on_track' and pace_status != 'on_track':
            continue
        elif status == 'behind' and pace_status not in ('behind', 'impossible', 'slightly_behind'):
            continue
        elif status == 'completed' and pace_status != 'completed':
            continue
        elif status == 'inactive' and not is_inactive:
            continue

        rows.append(row)

    if sort == 'percent':
        rows.sort(key=lambda r: (r['percent'], r['full_name'].lower()), reverse=True)
    elif sort == 'last_log':
        rows.sort(key=lambda r: (r['last_log_date'] or datetime.date.min, r['full_name'].lower()), reverse=True)
    else:
        rows.sort(key=lambda r: r['full_name'].lower())

    return rows


def overview_stats(coordinator, today=None):
    """Compute summary tiles, Needs Attention list (up to 8), and section cards."""
    rows = roster(coordinator, today=today)
    sections = list(sections_for_coordinator(coordinator))

    completed = sum(1 for r in rows if r['percent'] >= Decimal('100.0'))
    on_track = sum(1 for r in rows if r['pace_status'] == 'on_track')
    behind = sum(1 for r in rows if r['pace_status'] in ('behind', 'impossible'))
    inactive_7_days = sum(1 for r in rows if r['is_inactive'])
    total_approved_hours = sum((r['approved_hours'] for r in rows), Decimal('0.00'))

    needs_attention = [
        r for r in rows
        if r['pace_status'] in ('behind', 'impossible') or r['is_inactive']
    ][:8]

    return {
        'total_students': len(rows),
        'completed': completed,
        'on_track': on_track,
        'behind': behind,
        'inactive_7_days': inactive_7_days,
        'total_approved_hours': total_approved_hours,
        'needs_attention': needs_attention,
        'sections': sections,
    }


def student_detail_data(coordinator, profile_id, today=None):
    """
    Look up a student strictly through students_visible_to(coordinator).
    Returns None if not visible. Never fetches or exposes activity notes.
    """
    today = today or timezone.localdate()
    student_profile = students_visible_to(coordinator).filter(pk=profile_id).first()
    if student_profile is None:
        return None

    student_user = student_profile.user
    placement = get_active_placement(student_user)
    full_name = (
        student_profile.full_name.strip()
        or student_user.get_full_name().strip()
        or student_user.username
    )

    totals = {
        'logged_total': Decimal('0.00'),
        'approved_total': Decimal('0.00'),
        'pending_total': Decimal('0.00'),
        'rejected_total': Decimal('0.00'),
        'pending_count': 0,
    }
    pace = None
    weekly_periods = []
    logs_qs = TimeLog.objects.none()

    if placement is not None:
        totals = totals_for_placement(placement)
        last_14 = last_14_days_hours_for_placement(placement, today)
        pace = compute_student_pace(placement, totals['logged_total'], last_14, today)
        weekly_periods = build_student_weekly_summary(placement, today=today)
        logs_qs = (
            TimeLog.objects
            .filter(placement=placement)
            .select_related('verification')
            .order_by('-log_date', '-time_in')
        )

    return {
        'student_profile': student_profile,
        'student_user': student_user,
        'full_name': full_name,
        'placement': placement,
        'totals': totals,
        'pace': pace,
        'weekly_periods': weekly_periods,
        'logs_qs': logs_qs,
    }


def recent_audit_logs_for_student(student_user, limit=10):
    """Return the last `limit` AuditLog entries for a student (date and action only)."""
    return list(
        AuditLog.objects
        .filter(student=student_user)
        .order_by('-created_at')[:limit]
    )
