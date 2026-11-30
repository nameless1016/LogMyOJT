from django.db.models import Q

from apps.time_log.models import TimeLog
from .selectors import placements_for_user


def get_active_placement(user):
    """Return the user's latest OJT placement, or None if not yet set up."""
    return placements_for_user(user).first()


def save_placement(user, form):
    """
    Save a validated PlacementForm for the given user.
    Returns (placement, out_of_range_count) where out_of_range_count is the
    number of existing TimeLog entries falling outside [start_date, end_date].
    Never deletes logs.
    """
    placement = form.save(commit=False)
    placement.user = user
    placement.save()

    out_of_range_count = TimeLog.objects.filter(placement=placement).filter(
        Q(log_date__lt=placement.start_date) | Q(log_date__gt=placement.end_date)
    ).count()

    return placement, out_of_range_count
