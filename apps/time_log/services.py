import datetime
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.utils import timezone

from .models import ActivityNote, TimeLog


class ApprovedLogLockedError(PermissionError):
    """Raised when attempting to modify or delete an approved time log."""


class OpenLogConflictError(Exception):
    """Raised when clock-in/out conflicts with an existing or previous open log."""

    def __init__(self, message, open_log=None):
        super().__init__(message)
        self.open_log = open_log


def calculate_hours(time_in, time_out, break_minutes=0):
    """
    Compute worked hours between time_in and time_out minus break_minutes,
    returned as a Decimal quantized to 2 decimal places (ROUND_HALF_UP).
    """
    if time_out <= time_in:
        raise ValueError("Time out must be after time in.")
    if break_minutes < 0:
        raise ValueError("Break minutes cannot be negative.")

    base_date = datetime.date.min
    dt_in = datetime.datetime.combine(base_date, time_in)
    dt_out = datetime.datetime.combine(base_date, time_out)
    total_seconds = int((dt_out - dt_in).total_seconds()) - (int(break_minutes) * 60)

    if total_seconds < 0:
        raise ValueError("Net duration cannot be negative.")

    return (Decimal(total_seconds) / Decimal(3600)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _sync_activity_note(log, note_text):
    note_text = (note_text or "").strip()
    if note_text:
        ActivityNote.objects.update_or_create(
            time_log=log,
            defaults={"description": note_text},
        )
    else:
        ActivityNote.objects.filter(time_log=log).delete()


@transaction.atomic
def create_log(placement, cleaned_data):
    """Create a new pending TimeLog and optional ActivityNote."""
    break_minutes = cleaned_data.get("break_minutes") or 0
    hours = calculate_hours(
        cleaned_data["time_in"],
        cleaned_data["time_out"],
        break_minutes,
    )
    log = TimeLog.objects.create(
        placement=placement,
        log_date=cleaned_data["log_date"],
        time_in=cleaned_data["time_in"],
        time_out=cleaned_data["time_out"],
        break_minutes=break_minutes,
        hours_computed=hours,
        status="pending",
    )
    _sync_activity_note(log, cleaned_data.get("note", ""))
    return log


@transaction.atomic
def update_log(log, cleaned_data):
    """
    Update an existing TimeLog and its ActivityNote.
    Approved logs cannot be edited; rejected logs reset to pending.
    """
    if log.status == "approved":
        raise ApprovedLogLockedError("Approved logs cannot be edited.")

    break_minutes = cleaned_data.get("break_minutes") or 0
    hours = calculate_hours(
        cleaned_data["time_in"],
        cleaned_data["time_out"],
        break_minutes,
    )
    log.log_date = cleaned_data["log_date"]
    log.time_in = cleaned_data["time_in"]
    log.time_out = cleaned_data["time_out"]
    log.break_minutes = break_minutes
    log.hours_computed = hours
    if log.status == "rejected":
        log.status = "pending"
    log.save()
    _sync_activity_note(log, cleaned_data.get("note", ""))
    return log


@transaction.atomic
def delete_log(log):
    """Delete a TimeLog unless it has been approved."""
    if log.status == "approved":
        raise ApprovedLogLockedError("Approved logs cannot be deleted.")
    log.delete()


@transaction.atomic
def clock_in(placement, now=None):
    """Create today's open TimeLog (time_out=None, hours=0.00, status='pending')."""
    local_now = timezone.localtime(now) if now is not None else timezone.localtime()
    today = local_now.date()
    current_time = local_now.time().replace(second=0, microsecond=0)

    prev_open = (
        TimeLog.objects.filter(placement=placement, time_out__isnull=True, log_date__lt=today)
        .order_by("-log_date")
        .first()
    )
    if prev_open is not None:
        raise OpenLogConflictError(
            f"You still have an open log from {prev_open.log_date}. Please edit it to add your time out.",
            open_log=prev_open,
        )

    existing_today = TimeLog.objects.filter(placement=placement, log_date=today).first()
    if existing_today is not None:
        raise OpenLogConflictError(
            f"A time log already exists for today ({today}).",
            open_log=existing_today,
        )

    return TimeLog.objects.create(
        placement=placement,
        log_date=today,
        time_in=current_time,
        time_out=None,
        break_minutes=0,
        hours_computed=Decimal("0.00"),
        status="pending",
    )


@transaction.atomic
def clock_out(placement, now=None):
    """Close today's open TimeLog and compute worked hours."""
    local_now = timezone.localtime(now) if now is not None else timezone.localtime()
    today = local_now.date()
    current_time = local_now.time().replace(second=0, microsecond=0)

    today_open = TimeLog.objects.filter(
        placement=placement, log_date=today, time_out__isnull=True
    ).first()
    if today_open is None:
        prev_open = (
            TimeLog.objects.filter(placement=placement, time_out__isnull=True, log_date__lt=today)
            .order_by("-log_date")
            .first()
        )
        if prev_open is not None:
            raise OpenLogConflictError(
                f"You still have an open log from {prev_open.log_date}. Please edit it to add your time out.",
                open_log=prev_open,
            )
        raise OpenLogConflictError("No open clock-in found for today.")

    if current_time <= today_open.time_in:
        raise ValueError("Clock-out time must be after clock-in time.")

    today_open.time_out = current_time
    today_open.hours_computed = calculate_hours(
        today_open.time_in, today_open.time_out, today_open.break_minutes
    )
    today_open.save()
    return today_open
