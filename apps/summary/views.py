import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.placement.services import get_active_placement
from .services import build_periods, escape_csv_cell, sync_progress_summaries


def _parse_view_mode(request):
    raw = request.GET.get('view', 'weekly').strip().lower()
    if raw not in ('weekly', 'monthly'):
        messages.warning(request, 'Invalid view filter; showing weekly summary.')
        return 'weekly', 'WEEKLY'
    return raw, ('WEEKLY' if raw == 'weekly' else 'MONTHLY')


@login_required(login_url='login:login')
def summary_view(request):
    """Weekly / Monthly OJT progress summary with live calculation and ProgressSummary sync."""
    view_mode, period_type = _parse_view_mode(request)
    placement = get_active_placement(request.user)
    profile = getattr(request.user, 'profile', None)
    today = timezone.localdate()

    periods = []
    page_obj = None
    chart_periods = []

    if placement:
        periods = build_periods(placement, period_type, today=today)
        if periods:
            sync_progress_summaries(placement, period_type, periods)
            page_size = 8 if period_type == 'WEEKLY' else 6
            paginator = Paginator(list(reversed(periods)), page_size)
            page_obj = paginator.get_page(request.GET.get('page'))
            chart_periods = list(reversed(page_obj.object_list))

    return render(request, 'summary/summary.html', {
        'profile': profile,
        'placement': placement,
        'view_mode': view_mode,
        'period_type': period_type,
        'page_obj': page_obj,
        'chart_periods': chart_periods,
        'active_tab': 'summary',
    })


@login_required(login_url='login:login')
def export_csv_view(request):
    """Export the logged-in student's weekly or monthly summary as an Excel-safe CSV."""
    view_mode, period_type = _parse_view_mode(request)
    placement = get_active_placement(request.user)
    today = timezone.localdate()

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="ojt_summary_{view_mode}.csv"'
    # UTF-8 BOM so Microsoft Excel opens Unicode/dates cleanly
    response.write('\ufeff')

    writer = csv.writer(response)
    writer.writerow([
        'Company',
        'Period Type',
        'Period Start',
        'Period End',
        'Total Hours',
        'Approved Hours',
        'Pending Hours',
        'Days Worked',
        'Avg Hours / Day',
        'Target Hours',
    ])

    if placement:
        periods = build_periods(placement, period_type, today=today)
        company_safe = escape_csv_cell(placement.company_name)
        for p in periods:
            writer.writerow([
                company_safe,
                escape_csv_cell(p['period_type']),
                escape_csv_cell(p['period_start'].isoformat()),
                escape_csv_cell(p['period_end'].isoformat()),
                escape_csv_cell(f"{p['total_hours']:.2f}"),
                escape_csv_cell(f"{p['approved_hours']:.2f}"),
                escape_csv_cell(f"{p['pending_hours']:.2f}"),
                escape_csv_cell(p['days_worked']),
                escape_csv_cell(f"{p['avg_hours_per_day']:.2f}"),
                escape_csv_cell(f"{p['target_hours']:.2f}"),
            ])

    return response
