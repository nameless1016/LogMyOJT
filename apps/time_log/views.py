import datetime
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.placement.services import get_active_placement
from . import selectors
from .forms import TimeLogForm
from .models import TimeLog
from .services import (
    ApprovedLogLockedError,
    OpenLogConflictError,
    clock_in,
    clock_out,
    create_log,
    delete_log,
    update_log,
)


def _parse_date_param(request, param_name, label):
    raw = request.GET.get(param_name, '').strip()
    if not raw:
        return None, ''
    try:
        return datetime.date.fromisoformat(raw), raw
    except ValueError:
        messages.error(request, f'Invalid "{label}" date filter. Please use YYYY-MM-DD.')
        return None, ''


@login_required(login_url='login:login')
def log_history(request):
    """
    Time Log History page (SQL JOIN demonstration).
    Lists time logs with placement (company, supervisor) and activity notes in a single query.
    """
    status_filter = request.GET.get('status', '').strip().lower()
    allowed_statuses = {'pending', 'approved', 'rejected'}

    qs = selectors.logs_with_placement_and_note(request.user).select_related('verification')

    if status_filter in allowed_statuses:
        qs = qs.filter(status=status_filter)

    date_from, date_from_raw = _parse_date_param(request, 'from', 'From')
    date_to, date_to_raw = _parse_date_param(request, 'to', 'To')

    if date_from and date_to and date_to < date_from:
        messages.error(request, '"To" date must be on or after "From" date.')
        date_from, date_from_raw = None, ''
        date_to, date_to_raw = None, ''
    else:
        if date_from:
            qs = qs.filter(log_date__gte=date_from)
        if date_to:
            qs = qs.filter(log_date__lte=date_to)

    total_hours = qs.aggregate(total=Sum('hours_computed'))['total'] or Decimal('0.00')

    paginator = Paginator(qs, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    for log in page_obj.object_list:
        try:
            verification = log.verification
        except TimeLog.verification.RelatedObjectDoesNotExist:
            verification = None
        if verification and verification.decision == 'pending':
            log.pending_verification = verification
            log.review_url = request.build_absolute_uri(
                reverse('verification:review', args=[verification.verification_code])
            )
        else:
            log.pending_verification = None
            log.review_url = ''

    profile = getattr(request.user, 'profile', None)

    context = {
        'page_obj': page_obj,
        'total_hours': total_hours,
        'selected_status': status_filter if status_filter in allowed_statuses else '',
        'date_from': date_from_raw,
        'date_to': date_to_raw,
        'profile': profile,
        'active_tab': 'time_logs',
    }
    return render(request, 'time_log/log_history.html', context)


@login_required(login_url='login:login')
def insights(request):
    """
    Time Log Insights page (SQL SUBQUERY demonstration).
    Shows days where logged hours exceed the student's own average hours,
    and logs missing an activity note.
    """
    avg_hours = selectors.average_hours(request.user)
    above_logs = list(selectors.above_average_logs(request.user))

    # Calculate difference above average for display
    if avg_hours:
        avg_decimal = Decimal(str(avg_hours))
        for log in above_logs:
            log.hours_diff = round(log.hours_computed - avg_decimal, 2)
    else:
        for log in above_logs:
            log.hours_diff = Decimal('0.00')

    missing_notes = selectors.logs_missing_notes(request.user)
    profile = getattr(request.user, 'profile', None)

    context = {
        'avg_hours': round(avg_hours, 2) if avg_hours is not None else None,
        'above_average_logs': above_logs,
        'above_count': len(above_logs),
        'missing_notes_logs': missing_notes,
        'missing_count': missing_notes.count(),
        'profile': profile,
        'active_tab': 'insights',
    }
    return render(request, 'time_log/insights.html', context)


@login_required(login_url='login:login')
def log_create(request):
    """Create a new time log entry for the user's active placement."""
    profile = getattr(request.user, 'profile', None)
    placement = get_active_placement(request.user)
    if not placement:
        messages.error(request, 'Please set up your OJT placement first before logging hours.')
        return redirect('placement:placement')

    if request.method == 'POST':
        form = TimeLogForm(request.POST, placement=placement)
        if form.is_valid():
            log = create_log(placement, form.cleaned_data)
            messages.success(request, f'Logged {log.hours_computed} hours for {log.log_date}.')
            return redirect('time_log:history')
    else:
        user_settings = getattr(request.user, 'settings', None)
        default_break = user_settings.default_break_minutes if user_settings else 0
        form = TimeLogForm(
            placement=placement,
            initial={
                'log_date': timezone.localdate().isoformat(),
                'time_in': '08:00',
                'time_out': '17:00',
                'break_minutes': default_break,
            },
        )

    return render(request, 'time_log/log_form.html', {
        'profile': profile,
        'form': form,
        'placement': placement,
        'is_edit': False,
        'active_tab': 'time_logs',
    })


@login_required(login_url='login:login')
def log_edit(request, pk):
    """Edit a pending or rejected time log owned by the logged-in user."""
    profile = getattr(request.user, 'profile', None)
    log = get_object_or_404(
        TimeLog.objects.select_related('placement', 'activity_note'),
        pk=pk,
        placement__user=request.user,
    )

    if log.status == 'approved':
        messages.error(request, 'Approved logs are locked and cannot be edited.')
        return redirect('time_log:history')

    if request.method == 'POST':
        form = TimeLogForm(request.POST, placement=log.placement, instance=log)
        if form.is_valid():
            try:
                updated = update_log(log, form.cleaned_data)
            except ApprovedLogLockedError as exc:
                messages.error(request, str(exc))
                return redirect('time_log:history')
            messages.success(request, f'Updated time log for {updated.log_date} ({updated.hours_computed} hrs).')
            return redirect('time_log:history')
    else:
        form = TimeLogForm(placement=log.placement, instance=log)

    return render(request, 'time_log/log_form.html', {
        'profile': profile,
        'form': form,
        'placement': log.placement,
        'log': log,
        'is_edit': True,
        'active_tab': 'time_logs',
    })


@login_required(login_url='login:login')
@require_POST
def log_delete(request, pk):
    """Delete a pending or rejected time log owned by the logged-in user (POST only)."""
    log = get_object_or_404(TimeLog, pk=pk, placement__user=request.user)
    try:
        log_date = log.log_date
        delete_log(log)
        messages.success(request, f'Deleted time log for {log_date}.')
    except ApprovedLogLockedError as exc:
        messages.error(request, str(exc))
    return redirect('time_log:history')


@login_required(login_url='login:login')
@require_POST
def clock_in_view(request):
    """Clock in for today (creates an open TimeLog with 0.00 hours)."""
    placement = get_active_placement(request.user)
    if not placement:
        messages.error(request, 'Please configure your OJT placement first before clocking in.')
        return redirect('home:home')

    try:
        log = clock_in(placement)
        messages.success(request, f'Clocked in at {log.time_in.strftime("%I:%M %p")}.')
    except OpenLogConflictError as exc:
        if exc.open_log and exc.open_log.time_out is None:
            messages.warning(request, str(exc))
        else:
            messages.error(request, str(exc))
    return redirect('home:home')


@login_required(login_url='login:login')
@require_POST
def clock_out_view(request):
    """Clock out for today's open TimeLog."""
    placement = get_active_placement(request.user)
    if not placement:
        messages.error(request, 'Please configure your OJT placement first before clocking out.')
        return redirect('home:home')

    try:
        log = clock_out(placement)
        messages.success(
            request,
            f'Clocked out at {log.time_out.strftime("%I:%M %p")} ({log.hours_computed} hrs logged).',
        )
    except OpenLogConflictError as exc:
        if exc.open_log and exc.open_log.time_out is None:
            messages.warning(request, str(exc))
        else:
            messages.error(request, str(exc))
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect('home:home')
