import datetime
from decimal import Decimal, ROUND_HALF_UP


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
