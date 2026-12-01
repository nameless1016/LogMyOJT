from datetime import timedelta
import re
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from apps.reminders.services import create_reminder
from apps.time_log.models import SupervisorVerification

DISCLAIMER_TEXT = "This is a simple digital approval, not a legally binding e-signature."
TOKEN_EXPIRY_DAYS = 14
RESEND_COOLDOWN_HOURS = 24


class VerificationError(Exception):
    """Raised when a student verification request violates business rules."""


class InvalidVerificationError(Exception):
    """Raised when a supervisor token is unknown, expired, cancelled, or already decided."""


def _student_display_name(user):
    full_name = user.get_full_name().strip()
    raw = full_name or user.username
    return re.sub(r'[\r\n]+', ' ', raw).strip()


def _build_review_url(request, token):
    path = reverse('verification:review', args=[token])
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def _validate_log_for_request(time_log, now):
    if time_log.status not in ('pending', 'rejected'):
        raise VerificationError('Only pending or rejected time logs can be sent for approval.')
    if time_log.time_out is None:
        raise VerificationError('Cannot request approval for an open time log. Please clock out first.')
    if not (time_log.placement.supervisor_email or '').strip():
        raise VerificationError('Your placement does not have a supervisor email configured.')

    existing = SupervisorVerification.objects.filter(time_log=time_log).first()
    if (
        existing
        and existing.decision == 'pending'
        and existing.sent_at is not None
        and (now - existing.sent_at) < timedelta(hours=RESEND_COOLDOWN_HOURS)
    ):
        raise VerificationError(
            'Approval was already requested within the last 24 hours. Please wait before resending.'
        )


def _create_or_refresh_verification(time_log, now):
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(days=TOKEN_EXPIRY_DAYS)
    verification, _ = SupervisorVerification.objects.update_or_create(
        time_log=time_log,
        defaults={
            'verification_code': token,
            'is_approved': False,
            'approved_at': None,
            'expires_at': expires_at,
            'sent_at': now,
            'decided_at': None,
            'remarks': '',
            'decision': 'pending',
        },
    )
    return verification


def _get_note_text(time_log):
    try:
        note = time_log.activity_note
        return note.description.strip() if note and note.description else 'No activity note provided.'
    except Exception:
        return 'No activity note provided.'


def _send_verification_email(recipient_email, student_name, entries_with_urls, expires_at):
    subject = f"OJT Time Log Approval Request from {student_name}"
    expiry_str = timezone.localtime(expires_at).strftime('%b %d, %Y %I:%M %p')

    plain_lines = [
        f"Hello,",
        "",
        f"{student_name} has submitted OJT time log(s) for your review:",
        "",
    ]
    html_items = []

    for time_log, review_url in entries_with_urls:
        note_text = _get_note_text(time_log)
        company = time_log.placement.company_name
        date_str = time_log.log_date.strftime('%Y-%m-%d')
        hours_str = f"{time_log.hours_computed} hrs"

        plain_lines.extend([
            f"- Company: {company}",
            f"  Date: {date_str}",
            f"  Hours: {hours_str}",
            f"  Note: {note_text}",
            f"  Review link: {review_url}",
            "",
        ])

        html_items.append(
            f"<li style='margin-bottom:14px;'>"
            f"<strong>{escape(company)}</strong> &mdash; {escape(date_str)} ({escape(hours_str)})<br>"
            f"<span>Note: {escape(note_text)}</span><br>"
            f"<a href='{escape(review_url)}'>Review &amp; Decide</a>"
            f"</li>"
        )

    plain_lines.extend([
        f"This link expires on {expiry_str}.",
        "",
        DISCLAIMER_TEXT,
    ])

    html_body = (
        f"<p>Hello,</p>"
        f"<p><strong>{escape(student_name)}</strong> has submitted OJT time log(s) for your review:</p>"
        f"<ul>{''.join(html_items)}</ul>"
        f"<p>This link expires on <strong>{escape(expiry_str)}</strong>.</p>"
        f"<p style='color:#6b7280;font-size:12px;'>{escape(DISCLAIMER_TEXT)}</p>"
    )

    send_mail(
        subject=subject,
        message='\n'.join(plain_lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient_email],
        html_message=html_body,
    )


def request_approval(time_log, request=None):
    """Create or refresh a verification token for one time log and email the supervisor."""
    now = timezone.now()
    _validate_log_for_request(time_log, now)

    with transaction.atomic():
        verification = _create_or_refresh_verification(time_log, now)

    student_name = _student_display_name(time_log.placement.user)
    review_url = _build_review_url(request, verification.verification_code)
    _send_verification_email(
        recipient_email=time_log.placement.supervisor_email.strip(),
        student_name=student_name,
        entries_with_urls=[(time_log, review_url)],
        expires_at=verification.expires_at,
    )
    return verification


def request_bulk_approval(time_logs, request=None):
    """
    Create or refresh verification tokens for multiple logs and send one email
    per supervisor email address listing each entry's review link.
    """
    logs = list(time_logs)
    if not logs:
        raise VerificationError('Please select at least one time log to request approval.')

    now = timezone.now()
    for log in logs:
        _validate_log_for_request(log, now)

    grouped = {}
    with transaction.atomic():
        for log in logs:
            verification = _create_or_refresh_verification(log, now)
            email = log.placement.supervisor_email.strip()
            review_url = _build_review_url(request, verification.verification_code)
            grouped.setdefault(email, []).append((log, review_url, verification.expires_at))

    for email, items in grouped.items():
        student_name = _student_display_name(items[0][0].placement.user)
        entries_with_urls = [(log, url) for log, url, _ in items]
        expires_at = items[0][2]
        _send_verification_email(
            recipient_email=email,
            student_name=student_name,
            entries_with_urls=entries_with_urls,
            expires_at=expires_at,
        )

    return len(logs)


def cancel_request(time_log):
    """Remove a pending verification request for a time log."""
    deleted, _ = SupervisorVerification.objects.filter(
        time_log=time_log,
        decision='pending',
    ).delete()
    if not deleted:
        raise VerificationError('No pending verification request found to cancel.')


def get_valid_verification(token):
    """Return a non-expired, pending SupervisorVerification for a token, or None."""
    if not token:
        return None
    now = timezone.now()
    verification = (
        SupervisorVerification.objects
        .select_related(
            'time_log',
            'time_log__placement',
            'time_log__placement__user',
            'time_log__activity_note',
        )
        .filter(verification_code=token, decision='pending')
        .first()
    )
    if verification is None:
        return None
    if verification.expires_at is not None and verification.expires_at <= now:
        return None
    return verification


def process_decision(token, decision, remarks=''):
    """
    Record a single-use supervisor decision inside an atomic transaction.
    Updates TimeLog.status, SupervisorVerification fields, and creates a Reminder.
    """
    if decision not in ('approved', 'rejected'):
        raise InvalidVerificationError('Invalid decision.')

    clean_remarks = (remarks or '').strip()
    if decision == 'rejected' and len(clean_remarks) < 5:
        raise VerificationError('Remarks of at least 5 characters are required when rejecting.')

    now = timezone.now()
    with transaction.atomic():
        verification = (
            SupervisorVerification.objects
            .select_for_update()
            .select_related('time_log', 'time_log__placement', 'time_log__placement__user')
            .filter(verification_code=token)
            .first()
        )
        if verification is None or verification.decision != 'pending':
            raise InvalidVerificationError('This link is not valid or has expired.')
        if verification.expires_at is not None and verification.expires_at <= now:
            raise InvalidVerificationError('This link is not valid or has expired.')

        time_log = verification.time_log
        if decision == 'approved':
            time_log.status = 'approved'
            verification.is_approved = True
            verification.approved_at = now
        else:
            time_log.status = 'rejected'
            verification.is_approved = False
            verification.approved_at = None

        verification.decision = decision
        verification.decided_at = now
        verification.remarks = clean_remarks

        time_log.save(update_fields=['status', 'updated_at'])
        verification.save(update_fields=[
            'decision',
            'decided_at',
            'remarks',
            'is_approved',
            'approved_at',
        ])

        supervisor_name = time_log.placement.supervisor_name or 'your supervisor'
        create_reminder(
            user=time_log.placement.user,
            reminder_type='approval_update',
            message=f"Your {time_log.log_date:%Y-%m-%d} log was {decision} by {supervisor_name}",
        )

    return verification
