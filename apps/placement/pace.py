from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP


def parse_working_days(working_days):
    """Parse comma-separated weekday indices ('0,1,2,3,4') or an iterable into a set of ints 0..6."""
    if working_days is None:
        return {0, 1, 2, 3, 4}
    if isinstance(working_days, str):
        parts = [p.strip() for p in working_days.split(',') if p.strip()]
    else:
        parts = list(working_days)
    parsed = {int(p) for p in parts if str(p).strip().isdigit() and 0 <= int(p) <= 6}
    return parsed


def count_working_days(start_date, end_date, working_days):
    """Count working days between start_date and end_date inclusive."""
    if end_date < start_date or not working_days:
        return 0
    total_days = (end_date - start_date).days + 1
    full_weeks, remainder = divmod(total_days, 7)
    count = full_weeks * len(working_days)
    start_weekday = start_date.weekday()
    for offset in range(remainder):
        if (start_weekday + offset) % 7 in working_days:
            count += 1
    return count


def add_working_days(start_date, num_days, working_days):
    """Advance start_date by num_days working days; returns None if num_days <= 0 or no working_days."""
    if num_days <= 0 or not working_days:
        return None
    current = start_date
    remaining = int(num_days)
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() in working_days:
            remaining -= 1
    return current


def compute_pace(
    required_hours,
    logged_hours,
    start_date,
    end_date,
    today,
    daily_hours=Decimal('8'),
    working_days='0,1,2,3,4',
    last_14_days_hours=Decimal('0'),
):
    """
    Pure pace calculation for an OJT placement.
    Returns a dict with remaining_hours, percent, days_left, working_days_left,
    required_per_working_day, recent_daily_average, projected_finish_date, status, message.
    """
    req = Decimal(str(required_hours))
    logged = max(Decimal('0.00'), Decimal(str(logged_hours)))
    daily = Decimal(str(daily_hours))
    recent_hours = max(Decimal('0.00'), Decimal(str(last_14_days_hours)))
    wd_set = parse_working_days(working_days)

    remaining_hours = max(Decimal('0.00'), req - logged).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    if req > 0:
        raw_pct = (logged / req) * Decimal('100')
        percent = max(Decimal('0.0'), min(Decimal('100.0'), raw_pct)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    else:
        percent = Decimal('100.0')

    days_left = max(0, (end_date - today).days) if today <= end_date else 0
    window_start = max(today, start_date)
    working_days_left = count_working_days(window_start, end_date, wd_set) if today <= end_date else 0

    if remaining_hours == Decimal('0.00'):
        required_per_working_day = Decimal('0.00')
    elif working_days_left > 0:
        required_per_working_day = (remaining_hours / Decimal(working_days_left)).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
    else:
        required_per_working_day = None

    recent_window_start = today - timedelta(days=13)
    recent_working_days = count_working_days(recent_window_start, today, wd_set)
    if recent_working_days > 0 and recent_hours > 0:
        recent_daily_average = (recent_hours / Decimal(recent_working_days)).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
    else:
        recent_daily_average = Decimal('0.00')

    if remaining_hours > 0 and recent_daily_average > 0 and wd_set:
        needed_days = int((remaining_hours / recent_daily_average).to_integral_value(rounding=ROUND_CEILING))
        projected_finish_date = add_working_days(today, needed_days, wd_set)
    else:
        projected_finish_date = None

    end_label = end_date.strftime('%b %d, %Y').replace(' 0', ' ')

    if logged >= req:
        status = 'completed'
        message = f"You have completed all {req} required hours!"
    elif today < start_date:
        status = 'not_started'
        start_label = start_date.strftime('%b %d, %Y').replace(' 0', ' ')
        message = f"Your OJT starts on {start_label}. {remaining_hours} hours to go."
    elif today > end_date:
        status = 'ended_incomplete'
        message = f"Your OJT end date ({end_label}) has passed with {remaining_hours} hours remaining."
    elif required_per_working_day is None or required_per_working_day > Decimal('12'):
        status = 'impossible'
        if required_per_working_day is None:
            message = f"No working days remain before {end_label} with {remaining_hours} hours left."
        else:
            message = (
                f"You would need {required_per_working_day:.1f} hours per working day "
                f"to finish by {end_label}, which exceeds 12 hours/day."
            )
    elif required_per_working_day > daily * Decimal('1.25'):
        status = 'behind'
        message = (
            f"You are behind pace: you need about {required_per_working_day:.1f} hours "
            f"per working day to finish by {end_label}."
        )
    elif required_per_working_day > daily:
        status = 'slightly_behind'
        message = (
            f"You are slightly behind: you need about {required_per_working_day:.1f} hours "
            f"per working day to finish by {end_label}."
        )
    else:
        status = 'on_track'
        message = (
            f"You are on track! You need about {required_per_working_day:.1f} hours "
            f"per working day to finish by {end_label}."
        )

    return {
        'remaining_hours': remaining_hours,
        'percent': percent,
        'days_left': days_left,
        'working_days_left': working_days_left,
        'required_per_working_day': required_per_working_day,
        'recent_daily_average': recent_daily_average,
        'projected_finish_date': projected_finish_date,
        'status': status,
        'message': message,
    }
