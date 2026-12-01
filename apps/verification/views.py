from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.time_log.models import SupervisorVerification, TimeLog
from .forms import DecisionForm
from .ratelimit import check_rate_limit
from .services import (
    DISCLAIMER_TEXT,
    PORTAL_DISCLAIMER_TEXT,
    PORTAL_SESSION_AGE,
    PORTAL_SESSION_KEY,
    InvalidVerificationError,
    VerificationError,
    cancel_request,
    decide_many,
    get_portal_history,
    get_portal_pending_groups,
    get_valid_verification,
    load_portal_token,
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


def _get_portal_email(request):
    email = (request.session.get(PORTAL_SESSION_KEY) or '').strip()
    return email or None


@require_GET
def portal_access_view(request, signed_token):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT}, status=429)

    email = load_portal_token(signed_token)
    if not email:
        return render(request, 'verification/invalid.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT})

    request.session[PORTAL_SESSION_KEY] = email
    request.session.set_expiry(PORTAL_SESSION_AGE)
    return redirect('verification:portal')


@require_GET
def portal_view(request):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT}, status=429)

    supervisor_email = _get_portal_email(request)
    if not supervisor_email:
        return render(request, 'verification/invalid.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT})

    student_groups, summary = get_portal_pending_groups(supervisor_email)
    response = render(request, 'verification/portal.html', {
        'supervisor_email': supervisor_email,
        'student_groups': student_groups,
        'summary': summary,
        'portal_nav': 'pending',
        'disclaimer': PORTAL_DISCLAIMER_TEXT,
    })
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
def portal_decide_view(request):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT}, status=429)

    supervisor_email = _get_portal_email(request)
    if not supervisor_email:
        return render(request, 'verification/invalid.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT})

    action = (request.POST.get('action') or '').strip()
    remarks = request.POST.get('remarks', '')

    if action == 'approve_all_student':
        try:
            student_id = int(request.POST.get('student_id', ''))
        except ValueError:
            student_id = None
        if not student_id:
            messages.error(request, 'Invalid student selection.')
            return redirect('verification:portal')

        entries = SupervisorVerification.objects.filter(
            time_log__placement__supervisor_email__iexact=supervisor_email,
            time_log__placement__user_id=student_id,
            decision='pending',
        )
        decision = 'approved'
        remarks = ''
    else:
        decision = action if action in ('approved', 'rejected') else (request.POST.get('decision') or '').strip()
        raw_ids = request.POST.getlist('verification_ids')
        try:
            selected_ids = [int(x) for x in raw_ids if str(x).strip()]
        except ValueError:
            selected_ids = []

        if not selected_ids:
            messages.error(request, 'Please select at least one entry.')
            return redirect('verification:portal')

        entries = SupervisorVerification.objects.filter(
            pk__in=selected_ids,
            time_log__placement__supervisor_email__iexact=supervisor_email,
            decision='pending',
        )

    try:
        count = decide_many(entries, decision=decision, remarks=remarks)
        verb = 'approved' if decision == 'approved' else 'rejected'
        messages.success(request, f'{count} time log entr{"y" if count == 1 else "ies"} {verb}.')
        return redirect('verification:portal')
    except (VerificationError, InvalidVerificationError) as exc:
        student_groups, summary = get_portal_pending_groups(supervisor_email)
        response = render(request, 'verification/portal.html', {
            'supervisor_email': supervisor_email,
            'student_groups': student_groups,
            'summary': summary,
            'portal_nav': 'pending',
            'portal_error': str(exc),
            'remarks_value': remarks,
            'disclaimer': PORTAL_DISCLAIMER_TEXT,
        })
        response['Cache-Control'] = 'no-store'
        return response


@require_GET
def portal_history_view(request):
    if not check_rate_limit(request, limit=20, period=3600):
        return render(request, 'verification/429.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT}, status=429)

    supervisor_email = _get_portal_email(request)
    if not supervisor_email:
        return render(request, 'verification/invalid.html', {'disclaimer': PORTAL_DISCLAIMER_TEXT})

    raw_student = (request.GET.get('student') or '').strip()
    try:
        student_id = int(raw_student) if raw_student else None
    except ValueError:
        student_id = None

    decision_filter = (request.GET.get('decision') or '').strip().lower()
    if decision_filter not in ('approved', 'rejected'):
        decision_filter = ''

    entries, student_options = get_portal_history(
        supervisor_email,
        student_id=student_id,
        decision_filter=decision_filter,
    )
    response = render(request, 'verification/portal_history.html', {
        'supervisor_email': supervisor_email,
        'entries': entries,
        'student_options': student_options,
        'selected_student': student_id,
        'selected_decision': decision_filter,
        'portal_nav': 'history',
        'disclaimer': PORTAL_DISCLAIMER_TEXT,
    })
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
def portal_logout_view(request):
    request.session.pop(PORTAL_SESSION_KEY, None)
    return render(request, 'verification/invalid.html', {
        'disclaimer': PORTAL_DISCLAIMER_TEXT,
        'signed_out': True,
    })
