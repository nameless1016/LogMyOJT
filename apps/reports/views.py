import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.placement.services import get_active_placement
from .forms import ReportForm
from .models import Report
from .services import build_report_pdf, get_report_logs_and_totals


def _user_reports_dir(user_id):
    return os.path.abspath(os.path.join(str(settings.MEDIA_ROOT), 'reports', str(user_id)))


def _safe_report_disk_path(user_id, filename):
    base_dir = _user_reports_dir(user_id)
    safe_name = os.path.basename(filename)
    full_path = os.path.abspath(os.path.join(base_dir, safe_name))
    if not full_path.startswith(base_dir + os.sep):
        raise ValueError('Invalid report path.')
    return base_dir, full_path


@login_required(login_url='login:login')
@require_GET
def reports_index(request):
    """Reports page with generator form and past reports history table."""
    placement = get_active_placement(request.user)
    profile = getattr(request.user, 'profile', None)
    form = ReportForm(placement=placement)
    history = (
        Report.objects
        .filter(placement__user=request.user)
        .select_related('placement')
        .order_by('-generated_at')
    )
    return render(request, 'reports/reports.html', {
        'profile': profile,
        'placement': placement,
        'form': form,
        'history': history,
        'active_tab': 'reports',
    })


@login_required(login_url='login:login')
@require_POST
def generate_report_view(request):
    """Validate range, build PDF, persist Report row & file, and return PDF attachment."""
    placement = get_active_placement(request.user)
    profile = getattr(request.user, 'profile', None)
    if placement is None:
        messages.error(request, 'Please set up an OJT placement before generating a report.')
        return redirect('reports:index')

    form = ReportForm(request.POST, placement=placement)
    if not form.is_valid():
        history = (
            Report.objects
            .filter(placement__user=request.user)
            .select_related('placement')
            .order_by('-generated_at')
        )
        return render(request, 'reports/reports.html', {
            'profile': profile,
            'placement': placement,
            'form': form,
            'history': history,
            'active_tab': 'reports',
        })

    start = form.cleaned_data['start_date']
    end = form.cleaned_data['end_date']
    only_approved = form.cleaned_data['only_approved']
    include_notes = form.cleaned_data['include_notes']

    logs, totals = get_report_logs_and_totals(placement, start, end, only_approved=only_approved)
    if not logs:
        messages.error(request, 'No time logs found in the selected date range.')
        return redirect('reports:index')

    pdf_bytes = build_report_pdf(
        user=request.user,
        placement=placement,
        start=start,
        end=end,
        only_approved=only_approved,
        include_notes=include_notes,
    )

    report = Report.objects.create(
        placement=placement,
        file_path='pending.pdf',
        total_hours_included=totals['logged'],
    )
    safe_filename = f'report-{report.pk}.pdf'
    report.file_path = safe_filename
    report.save(update_fields=['file_path'])

    base_dir, full_path = _safe_report_disk_path(request.user.pk, safe_filename)
    os.makedirs(base_dir, exist_ok=True)
    with open(full_path, 'wb') as f:
        f.write(pdf_bytes)

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{safe_filename}"'
    return response


@login_required(login_url='login:login')
@require_GET
def download_report_view(request, pk):
    """Download a previously generated report (owner only, 404 otherwise)."""
    report = get_object_or_404(Report, pk=pk, placement__user=request.user)
    safe_filename = f'report-{report.pk}.pdf'
    base_dir, full_path = _safe_report_disk_path(request.user.pk, safe_filename)

    if os.path.exists(full_path):
        with open(full_path, 'rb') as f:
            pdf_bytes = f.read()
    else:
        placement = report.placement
        pdf_bytes = build_report_pdf(
            user=request.user,
            placement=placement,
            start=placement.start_date,
            end=placement.end_date,
            only_approved=False,
            include_notes=True,
        )
        os.makedirs(base_dir, exist_ok=True)
        with open(full_path, 'wb') as f:
            f.write(pdf_bytes)

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{safe_filename}"'
    return response
