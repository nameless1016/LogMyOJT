from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.placement.pace import compute_pace
from apps.placement.services import get_active_placement
from apps.reminders.services import generate_daily_reminders
from apps.time_log.models import TimeLog
from apps.time_log.selectors import last_14_days_hours_for_placement, totals_for_placement


@login_required(login_url='login:login')
def home_view(request):
    """
    Home feature — the student dashboard.
    Displays live OJT progress, conditional totals, pace status,
    open clock-in status, and recent activity logs.
    """
    profile = getattr(request.user, 'profile', None)
    placement = get_active_placement(request.user)
    today = timezone.localdate()

    stats = {
        'logged_total': Decimal('0.00'),
        'approved_total': Decimal('0.00'),
        'pending_total': Decimal('0.00'),
        'rejected_total': Decimal('0.00'),
        'pending_count': 0,
        'hours_remaining': Decimal('0.00'),
        'progress_percent': Decimal('0.0'),
        'recent_logs': [],
        'today': today.isoformat(),
    }

    pace = None
    today_open_log = None
    prev_open_log = None

    if placement:
        generate_daily_reminders(request.user, today=today)
        totals = totals_for_placement(placement)
        last_14_hours = last_14_days_hours_for_placement(placement, today)
        pace = compute_pace(
            required_hours=placement.required_hours,
            logged_hours=totals['logged_total'],
            start_date=placement.start_date,
            end_date=placement.end_date,
            today=today,
            daily_hours=placement.daily_hours,
            working_days=placement.working_days,
            last_14_days_hours=last_14_hours,
        )
        stats.update({
            'logged_total': totals['logged_total'],
            'approved_total': totals['approved_total'],
            'pending_total': totals['pending_total'],
            'rejected_total': totals['rejected_total'],
            'pending_count': totals['pending_count'],
            'hours_remaining': pace['remaining_hours'],
            'progress_percent': pace['percent'],
            'recent_logs': TimeLog.objects.filter(placement=placement).select_related('activity_note').order_by('-log_date', '-created_at')[:5],
        })
        today_open_log = TimeLog.objects.filter(placement=placement, log_date=today, time_out__isnull=True).first()
        prev_open_log = (
            TimeLog.objects.filter(placement=placement, log_date__lt=today, time_out__isnull=True)
            .order_by('-log_date')
            .first()
        )

    return render(request, 'home/home.html', {
        'profile': profile,
        'placement': placement,
        'stats': stats,
        'pace': pace,
        'today_open_log': today_open_log,
        'prev_open_log': prev_open_log,
        'show_reports_tab': True,
        'active_tab': 'dashboard',
    })


def healthz_view(request):
    """Lightweight unauthenticated health check endpoint for Render/uptime probes."""
    return HttpResponse('ok', content_type='text/plain', status=200)
