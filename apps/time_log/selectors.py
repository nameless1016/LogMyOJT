from datetime import timedelta
from decimal import Decimal
from django.db.models import Avg, Count, Q, Subquery, Sum
from .models import ActivityNote, TimeLog


# ==============================================================================
# EQUIVALENT SQL QUERY (SQL JOIN):
# ------------------------------------------------------------------------------
# SELECT 
#     t.id, t.log_date, t.time_in, t.time_out, t.hours_computed, t.status,
#     p.company_name, p.supervisor_name,
#     n.description AS activity_note
# FROM time_log t
# INNER JOIN ojt_placement p ON t.placement_id = p.id
# LEFT OUTER JOIN activity_note n ON n.time_log_id = t.id
# WHERE p.user_id = <user_id>
# ORDER BY t.log_date DESC, t.time_in DESC;
# ==============================================================================
def logs_with_placement_and_note(user):
    """
    JOIN time_log with ojt_placement and activity_note in ONE query.

    select_related follows the ForeignKey ('placement') and the reverse OneToOne
    ('activity_note') using a SQL JOIN so no extra queries are run per row (avoids N+1).
    - Placement is joined via INNER JOIN because placement_id is a non-null foreign key.
    - ActivityNote is joined via LEFT OUTER JOIN because a time log entry may not have
      an activity note attached yet.
    """
    return (
        TimeLog.objects
        .select_related('placement', 'activity_note')
        .filter(placement__user=user)
        .order_by('-log_date', '-time_in')
    )


# ==============================================================================
# EQUIVALENT SQL QUERY (SQL SUBQUERY 1 — Above-Average Days):
# ------------------------------------------------------------------------------
# SELECT 
#     t.id, t.log_date, t.hours_computed, t.status,
#     p.company_name
# FROM time_log t
# INNER JOIN ojt_placement p ON t.placement_id = p.id
# WHERE p.user_id = <user_id>
#   AND t.hours_computed > 0
#   AND t.hours_computed > (
#       -- INNER SUBQUERY: Computes the user's personal average daily hours
#       SELECT AVG(t2.hours_computed)
#       FROM time_log t2
#       INNER JOIN ojt_placement p2 ON t2.placement_id = p2.id
#       WHERE p2.user_id = <user_id> AND t2.hours_computed > 0
#   )
# ORDER BY t.hours_computed DESC, t.log_date DESC;
# ==============================================================================
def above_average_logs(user):
    """
    Logs with more hours than this user's average day (SUBQUERY).

    INNER query: Computes the scalar average of hours_computed for this specific user's
                 non-zero time logs.
    OUTER query: Filters time_log rows for this user where hours_computed is strictly greater
                 than that scalar subquery result.
    """
    own_logs = TimeLog.objects.filter(placement__user=user, hours_computed__gt=0)
    avg_hours = (
        own_logs
        .values('placement__user')
        .annotate(avg=Avg('hours_computed'))
        .values('avg')[:1]
    )
    return (
        own_logs
        .select_related('placement')
        .filter(hours_computed__gt=Subquery(avg_hours))
        .order_by('-hours_computed', '-log_date')
    )


# ==============================================================================
# EQUIVALENT SQL QUERY (AGGREGATE — User's Daily Average Hours):
# ------------------------------------------------------------------------------
# SELECT AVG(t.hours_computed) AS avg_hours
# FROM time_log t
# INNER JOIN ojt_placement p ON t.placement_id = p.id
# WHERE p.user_id = <user_id> AND t.hours_computed > 0;
# ==============================================================================
def average_hours(user):
    """
    Returns the user's average logged hours per day as a Decimal/float,
    or None if no non-zero logs exist (used for stat displays).
    """
    return (
        TimeLog.objects
        .filter(placement__user=user, hours_computed__gt=0)
        .aggregate(avg=Avg('hours_computed'))['avg']
    )


# ==============================================================================
# EQUIVALENT SQL QUERY (SQL SUBQUERY 2 — Logs Missing Notes via NOT IN):
# ------------------------------------------------------------------------------
# SELECT 
#     t.id, t.log_date, t.time_in, t.time_out, t.hours_computed, t.status,
#     p.company_name
# FROM time_log t
# INNER JOIN ojt_placement p ON t.placement_id = p.id
# WHERE p.user_id = <user_id>
#   AND t.id NOT IN (
#       -- INNER SUBQUERY: All time_log IDs that already have an activity note
#       SELECT time_log_id FROM activity_note
#   )
# ORDER BY t.log_date DESC, t.time_in DESC;
# ==============================================================================
def logs_missing_notes(user):
    """
    Logs whose id is NOT in the set of time_log_ids that have an activity note (SUBQUERY).

    INNER query: SELECT time_log_id FROM activity_note.
    OUTER query: SELECT ... FROM time_log WHERE id NOT IN (SELECT time_log_id FROM activity_note).
    """
    noted_ids = ActivityNote.objects.values('time_log_id')
    return (
        TimeLog.objects
        .filter(placement__user=user)
        .exclude(id__in=Subquery(noted_ids))
        .select_related('placement')
        .order_by('-log_date', '-time_in')
    )


def totals_for_placement(placement):
    """
    Aggregate logged, approved, pending, and rejected hour totals (plus pending count)
    for a placement using conditional Sum. Open logs (time_out is None) count as 0.
    """
    closed = Q(time_out__isnull=False)
    agg = TimeLog.objects.filter(placement=placement).aggregate(
        logged_total=Sum('hours_computed', filter=closed),
        approved_total=Sum('hours_computed', filter=closed & Q(status='approved')),
        pending_total=Sum('hours_computed', filter=closed & Q(status='pending')),
        rejected_total=Sum('hours_computed', filter=closed & Q(status='rejected')),
        pending_count=Count('id', filter=closed & Q(status='pending')),
    )
    return {
        'logged_total': agg['logged_total'] or Decimal('0.00'),
        'approved_total': agg['approved_total'] or Decimal('0.00'),
        'pending_total': agg['pending_total'] or Decimal('0.00'),
        'rejected_total': agg['rejected_total'] or Decimal('0.00'),
        'pending_count': agg['pending_count'] or 0,
    }


def last_14_days_hours_for_placement(placement, today):
    """Return total closed hours logged in the last 14 calendar days [today-13, today]."""
    start_window = today - timedelta(days=13)
    total = (
        TimeLog.objects
        .filter(
            placement=placement,
            time_out__isnull=False,
            log_date__gte=start_window,
            log_date__lte=today,
        )
        .aggregate(total=Sum('hours_computed'))['total']
    )
    return total or Decimal('0.00')
