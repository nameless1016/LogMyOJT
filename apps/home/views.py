from decimal import Decimal
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render

from apps.placement.services import get_active_placement
from apps.time_log.models import TimeLog


@login_required(login_url='login:login')
def home_view(request):
    """
    Home feature — the student dashboard.
    Displays live OJT progress, hours summary, active placement details,
    open clock-in status, and recent activity logs.
    """
    profile = getattr(request.user, 'profile', None)
    placement = get_active_placement(request.user)
    today = timezone.localdate()

    stats = {
        'total_logged': Decimal('0.00'),
        'hours_remaining': Decimal('0.00'),
        'progress_percent': 0.0,
        'recent_logs': [],
        'today': today.isoformat(),
    }

    today_open_log = None
    prev_open_log = None

    if placement:
        total = TimeLog.objects.filter(placement=placement).aggregate(total=Sum('hours_computed'))['total'] or Decimal('0.00')
        stats['total_logged'] = total
        stats['hours_remaining'] = max(Decimal('0.00'), placement.required_hours - total)
        if placement.required_hours > 0:
            stats['progress_percent'] = min(100.0, round(float(total / placement.required_hours) * 100, 1))
        stats['recent_logs'] = TimeLog.objects.filter(placement=placement).select_related('activity_note').order_by('-log_date', '-created_at')[:5]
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
        'today_open_log': today_open_log,
        'prev_open_log': prev_open_log,
        'active_tab': 'dashboard',
    })
