import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from apps.placement.pace import count_working_days, parse_working_days
from apps.reports.models import ProgressSummary
from .selectors import logs_for_placement_in_range


def week_range(target_date):
    """Return (monday, sunday) for the ISO week containing target_date."""
    monday = target_date - timedelta(days=target_date.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def month_range(target_date):
    """Return (first_day, last_day) for the calendar month containing target_date."""
    first_day = date(target_date.year, target_date.month, 1)
    last_day = date(target_date.year, target_date.month, calendar.monthrange(target_date.year, target_date.month)[1])
    return first_day, last_day


def _iter_period_bounds(start_date, end_date, period_type):
    if period_type == 'WEEKLY':
        cur_start, cur_end = week_range(start_date)
        while cur_start <= end_date:
            yield cur_start, cur_end
            cur_start = cur_start + timedelta(days=7)
            cur_end = cur_start + timedelta(days=6)
    elif period_type == 'MONTHLY':
        cur_start, cur_end = month_range(start_date)
        while cur_start <= end_date:
            yield cur_start, cur_end
            next_day = cur_end + timedelta(days=1)
            cur_start, cur_end = month_range(next_day)
    else:
        raise ValueError(f"Unsupported period_type: {period_type}")


def build_periods(placement, period_type, today=None):
    """
    Build weekly or monthly summary dicts for every period overlapping
    [placement.start_date, min(placement.end_date, today)].
    Periods with no logs are included with zero totals.
    """
    if period_type not in ('WEEKLY', 'MONTHLY'):
        raise ValueError("period_type must be 'WEEKLY' or 'MONTHLY'.")

    today = today or timezone.localdate()
    effective_end = min(placement.end_date, today)
    if placement.start_date > effective_end:
        return []

    bounds = list(_iter_period_bounds(placement.start_date, effective_end, period_type))
    if not bounds:
        return []

    query_start = bounds[0][0]
    query_end = bounds[-1][1]
    logs = logs_for_placement_in_range(placement, query_start, query_end)

    buckets = {
        p_start: {
            'total_hours': Decimal('0.00'),
            'approved_hours': Decimal('0.00'),
            'pending_hours': Decimal('0.00'),
            'worked_dates': set(),
        }
        for p_start, _ in bounds
    }

    for log in logs:
        key = week_range(log.log_date)[0] if period_type == 'WEEKLY' else month_range(log.log_date)[0]
        bucket = buckets.get(key)
        if bucket is None:
            continue
        hours = log.hours_computed
        bucket['total_hours'] += hours
        if log.status == 'approved':
            bucket['approved_hours'] += hours
        elif log.status == 'pending':
            bucket['pending_hours'] += hours
        if hours > 0:
            bucket['worked_dates'].add(log.log_date)

    working_days_set = parse_working_days(placement.working_days)
    periods = []
    max_hours = Decimal('0.00')

    for p_start, p_end in bounds:
        bucket = buckets[p_start]
        days_worked = len(bucket['worked_dates'])
        total_hours = bucket['total_hours'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if days_worked > 0:
            avg_per_day = (total_hours / Decimal(days_worked)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        else:
            avg_per_day = Decimal('0.00')

        overlap_start = max(p_start, placement.start_date)
        overlap_end = min(p_end, placement.end_date)
        wd_count = count_working_days(overlap_start, overlap_end, working_days_set)
        target_hours = (placement.daily_hours * Decimal(wd_count)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if total_hours > max_hours:
            max_hours = total_hours

        label = (
            f"{p_start:%b %d} – {p_end:%b %d, %Y}"
            if period_type == 'WEEKLY'
            else f"{p_start:%B %Y}"
        )
        short_label = f"{p_start:%m/%d}" if period_type == 'WEEKLY' else f"{p_start:%b %y}"

        periods.append({
            'period_type': period_type,
            'period_start': p_start,
            'period_end': p_end,
            'label': label,
            'short_label': short_label,
            'total_hours': total_hours,
            'approved_hours': bucket['approved_hours'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'pending_hours': bucket['pending_hours'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'days_worked': days_worked,
            'avg_hours_per_day': avg_per_day,
            'target_hours': target_hours,
            'bar_percent': 0,
        })

    scale_max = max(max_hours, Decimal('1.00'))
    for p in periods:
        pct = int(((p['total_hours'] / scale_max) * Decimal('100')).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        bar_h = int(((p['total_hours'] / scale_max) * Decimal('120')).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        p['bar_percent'] = pct
        p['bar_height'] = bar_h
        p['bar_y'] = 120 - bar_h

    return periods


def sync_progress_summaries(placement, period_type, periods):
    """Persist computed period totals to ProgressSummary using update_or_create."""
    with transaction.atomic():
        for p in periods:
            ProgressSummary.objects.update_or_create(
                placement=placement,
                period_type=period_type,
                period_start=p['period_start'],
                defaults={
                    'period_end': p['period_end'],
                    'total_hours': p['total_hours'],
                },
            )


def escape_csv_cell(value):
    """Prefix a single quote to cells starting with =, +, -, or @ to prevent CSV injection."""
    text = '' if value is None else str(value)
    if text and text[0] in ('=', '+', '-', '@'):
        return "'" + text
    return text
