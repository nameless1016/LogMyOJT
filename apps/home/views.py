from decimal import Decimal
import datetime
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render, redirect

from apps.placement.services import get_active_placement
from apps.time_log.models import TimeLog, ActivityNote
from apps.time_log.services import calculate_hours


@login_required(login_url='login:login')
def home_view(request):
    """
    Home feature — the student dashboard.
    Displays live OJT progress, hours summary, active placement details,
    and recent activity logs. Allows quick time entry.
    """
    profile = getattr(request.user, 'profile', None)
    placement = get_active_placement(request.user)

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'log_time':
            if not placement:
                messages.error(request, 'Please configure your OJT placement first before logging hours.')
                return redirect('home:home')

            log_date_val = request.POST.get('log_date', '').strip()
            time_in_val = request.POST.get('time_in', '').strip()
            time_out_val = request.POST.get('time_out', '').strip()
            description = request.POST.get('description', '').strip()

            try:
                log_date = datetime.date.fromisoformat(log_date_val)
                t_in = datetime.datetime.strptime(time_in_val, "%H:%M").time()
                t_out = datetime.datetime.strptime(time_out_val, "%H:%M").time()
                computed = calculate_hours(t_in, t_out)
            except ValueError as exc:
                msg = str(exc) if "Time out must be after time in." in str(exc) else "Invalid date or time entered. Please verify."
                messages.error(request, msg)
                return redirect('home:home')
            except Exception:
                messages.error(request, 'Invalid date or time entered. Please verify.')
                return redirect('home:home')

            time_log = TimeLog.objects.create(
                placement=placement,
                log_date=log_date,
                time_in=t_in,
                time_out=t_out,
                hours_computed=computed,
                status='pending',
            )

            if description:
                ActivityNote.objects.create(time_log=time_log, description=description)

            messages.success(request, f"Successfully logged {computed} hours for {log_date}!")
            return redirect('home:home')

    # Compute metrics if placement exists
    stats = {
        'total_logged': Decimal('0.00'),
        'hours_remaining': Decimal('0.00'),
        'progress_percent': 0.0,
        'recent_logs': [],
        'today': timezone.localdate().isoformat(),
    }

    if placement:
        total = TimeLog.objects.filter(placement=placement).aggregate(total=Sum('hours_computed'))['total'] or Decimal('0.00')
        stats['total_logged'] = total
        stats['hours_remaining'] = max(Decimal('0.00'), placement.required_hours - total)
        if placement.required_hours > 0:
            stats['progress_percent'] = min(100.0, round(float(total / placement.required_hours) * 100, 1))
        stats['recent_logs'] = TimeLog.objects.filter(placement=placement).select_related('activity_note').order_by('-log_date', '-created_at')[:5]

    return render(request, 'home/home.html', {
        'profile': profile,
        'placement': placement,
        'stats': stats,
        'active_tab': 'dashboard',
    })
