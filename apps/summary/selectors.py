from apps.time_log.models import TimeLog


def logs_for_placement_in_range(placement, start_date, end_date):
    """Return closed TimeLog rows for a placement within [start_date, end_date]."""
    return list(
        TimeLog.objects
        .filter(
            placement=placement,
            time_out__isnull=False,
            log_date__gte=start_date,
            log_date__lte=end_date,
        )
        .order_by('log_date', 'time_in')
    )
