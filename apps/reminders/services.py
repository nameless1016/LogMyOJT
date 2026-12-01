import datetime
from datetime import timedelta

from django.utils import timezone

from apps.placement.pace import compute_pace, parse_working_days
from apps.placement.services import get_active_placement
from apps.time_log.models import TimeLog
from apps.time_log.selectors import last_14_days_hours_for_placement, totals_for_placement
from apps.user_settings.models import UserSettings
from .models import Reminder


def create_reminder(user, reminder_type, message):
    """Create a Reminder notification for the given user."""
    return Reminder.objects.create(
        user=user,
        reminder_type=reminder_type,
        message=message[:255],
    )


def email_notifications_enabled(user):
    """Return True if user has email notifications enabled (defaults to True)."""
    pref = UserSettings.objects.filter(user=user).values_list('email_notifications', flat=True).first()
    if pref is None:
        return True
    return bool(pref)


def _local_day_bounds(local_date):
    tz = timezone.get_current_timezone()
    day_start = timezone.make_aware(datetime.datetime.combine(local_date, datetime.time.min), tz)
    day_end = day_start + timedelta(days=1)
    return day_start, day_end


def _already_sent_today(user, reminder_type, local_date):
    day_start, day_end = _local_day_bounds(local_date)
    return Reminder.objects.filter(
        user=user,
        reminder_type=reminder_type,
        sent_at__gte=day_start,
        sent_at__lt=day_end,
    ).exists()


def generate_daily_reminders(user, today=None, now_time=None):
    """
    Idempotently generate at most one reminder per type per local date for:
    - 'daily_reminder': working day inside placement dates, no log today, local time >= 16:00
    - 'missing_timeout': an earlier log (log_date < today) is still open
    - 'pace_alert': pace status is 'behind' or 'impossible'
    Returns the list of newly created Reminder instances.
    """
    today = today or timezone.localdate()
    current_time = now_time or timezone.localtime().time()

    user_settings = (
        UserSettings.objects
        .filter(user=user)
        .only('in_app_reminders', 'reminder_time')
        .first()
    )
    if user_settings is not None and not user_settings.in_app_reminders:
        return []
    cutoff_time = user_settings.reminder_time if user_settings is not None else datetime.time(17, 0)

    placement = get_active_placement(user)
    if placement is None:
        return []

    created = []

    # 1. Daily log reminder (working day, inside placement dates, no log today, after reminder_time)
    working_days = parse_working_days(placement.working_days)
    in_range = placement.start_date <= today <= placement.end_date
    is_working_day = today.weekday() in working_days
    if in_range and is_working_day and current_time >= cutoff_time:
        has_log_today = TimeLog.objects.filter(placement=placement, log_date=today).exists()
        if not has_log_today and not _already_sent_today(user, 'daily_reminder', today):
            created.append(
                create_reminder(
                    user,
                    'daily_reminder',
                    f"Don't forget to log your OJT hours for {today:%Y-%m-%d}.",
                )
            )

    # 2. Missing time_out on an earlier log
    open_earlier = (
        TimeLog.objects
        .filter(placement=placement, log_date__lt=today, time_out__isnull=True)
        .order_by('-log_date')
        .first()
    )
    if open_earlier is not None and not _already_sent_today(user, 'missing_timeout', today):
        created.append(
            create_reminder(
                user,
                'missing_timeout',
                f"Your {open_earlier.log_date:%Y-%m-%d} time log is still open — please add a time out.",
            )
        )

    # 3. Pace alert (status 'behind' or 'impossible')
    totals = totals_for_placement(placement)
    last_14 = last_14_days_hours_for_placement(placement, today)
    pace = compute_pace(
        required_hours=placement.required_hours,
        logged_hours=totals['logged_total'],
        start_date=placement.start_date,
        end_date=placement.end_date,
        today=today,
        daily_hours=placement.daily_hours,
        working_days=placement.working_days,
        last_14_days_hours=last_14,
    )
    if pace['status'] in ('behind', 'impossible') and not _already_sent_today(user, 'pace_alert', today):
        created.append(
            create_reminder(
                user,
                'pace_alert',
                pace['message'],
            )
        )

    return created
