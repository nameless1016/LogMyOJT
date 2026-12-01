from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.time_log.models import TimeLog
from .forms import DecisionForm
from .ratelimit import check_rate_limit
from .services import (
    DISCLAIMER_TEXT,
    InvalidVerificationError,
    VerificationError,
    cancel_request,
    get_valid_verification,
    process_decision,
    request_approval,
    request_bulk_approval,
)


@login_required(login_url='login:login')
@require_POST
def request_view(request, pk):
    time_log = get_object_or_404(TimeLog, pk=pk, placement__user=request.user)
    try:
        request_approval(time_log, request=request)
        messages.success(
            request,
            f'Approval request sent to {time_log.placement.supervisor_email} for {time_log.log_date:%Y-%m-%d}.',
        )
    except VerificationError as exc:
        messages.error(request, str(exc))
    return redirect('time_log:history')


@login_required(login_url='login:login')
@require_POST
def resend_view(request, pk):
    time_log = get_object_or_404(TimeLog, pk=pk, placement__user=request.user)
    try:
        request_approval(time_log, request=request)
        messages.success(
            request,
            f'Approval link resent to {time_log.placement.supervisor_email} for {time_log.log_date:%Y-%m-%d}.',
        )
    except VerificationError as exc:
        messages.error(request, str(exc))
    return redirect('time_log:history')


@login_required(login_url='login:login')
@require_POST
def cancel_view(request, pk):
    time_log = get_object_or_404(TimeLog, pk=pk, placement__user=request.user)
    try:
        cancel_request(time_log)
        messages.success(request, f'Verification request for {time_log.log_date:%Y-%m-%d} cancelled.')
    except VerificationError as exc:
        messages.error(request, str(exc))
    return redirect('time_log:history')


@login_required(login_url='login:login')
@require_POST
def bulk_view(request):
    raw_ids = request.POST.getlist('log_ids')
    try:
        log_ids = [int(x) for x in raw_ids if str(x).strip()]
    except ValueError:
        messages.error(request, 'Invalid selection.')
        return redirect('time_log:history')

    if not log_ids:
        messages.error(request, 'Please select at least one time log to request approval.')
        return redirect('time_log:history')

    logs = list(
        TimeLog.objects
        .select_related('placement', 'placement__user', 'activity_note')
        .filter(pk__in=log_ids, placement__user=request.user)
    )
    if len(logs) != len(set(log_ids)):
        messages.error(request, 'One or more selected time logs could not be found.')
        return redirect('time_log:history')

    try:
        count = request_bulk_approval(logs, request=request)
        messages.success(request, f'Approval request sent for {count} selected time log(s).')
    except VerificationError as exc:
        messages.error(request, str(exc))
    return redirect('time_log:history')


@require_GET
def review_view(request, token):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': DISCLAIMER_TEXT}, status=429)

    verification = get_valid_verification(token)
    if verification is None:
        return render(request, 'verification/invalid.html', {'disclaimer': DISCLAIMER_TEXT})

    return render(request, 'verification/review.html', {
        'verification': verification,
        'time_log': verification.time_log,
        'placement': verification.time_log.placement,
        'student': verification.time_log.placement.user,
        'form': DecisionForm(),
        'disclaimer': DISCLAIMER_TEXT,
    })


@require_POST
def decide_view(request, token):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': DISCLAIMER_TEXT}, status=429)

    verification = get_valid_verification(token)
    if verification is None:
        return render(request, 'verification/invalid.html', {'disclaimer': DISCLAIMER_TEXT})

    form = DecisionForm(request.POST)
    if not form.is_valid():
        return render(request, 'verification/review.html', {
            'verification': verification,
            'time_log': verification.time_log,
            'placement': verification.time_log.placement,
            'student': verification.time_log.placement.user,
            'form': form,
            'disclaimer': DISCLAIMER_TEXT,
        })

    try:
        updated = process_decision(
            token=token,
            decision=form.cleaned_data['decision'],
            remarks=form.cleaned_data['remarks'],
        )
    except InvalidVerificationError:
        return render(request, 'verification/invalid.html', {'disclaimer': DISCLAIMER_TEXT})
    except VerificationError as exc:
        form.add_error('remarks', str(exc))
        return render(request, 'verification/review.html', {
            'verification': verification,
            'time_log': verification.time_log,
            'placement': verification.time_log.placement,
            'student': verification.time_log.placement.user,
            'form': form,
            'disclaimer': DISCLAIMER_TEXT,
        })

    return render(request, 'verification/thanks.html', {
        'verification': updated,
        'time_log': updated.time_log,
        'decision': updated.decision,
        'disclaimer': DISCLAIMER_TEXT,
    })
