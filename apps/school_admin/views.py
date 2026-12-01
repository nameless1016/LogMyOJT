import csv

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.summary.services import escape_csv_cell
from .forms import SectionForm
from .models import Section
from .permissions import coordinator_required
from .selectors import overview_stats, roster, sections_for_coordinator, student_detail_data
from .services import (
    build_coordinator_report_pdf,
    create_section,
    record_audit,
    regenerate_section_code,
    toggle_section_active,
)

ALLOWED_STATUS_FILTERS = {'on_track', 'behind', 'completed', 'inactive'}
ALLOWED_SORTS = {'name', 'percent', 'last_log'}


def _parse_student_filters(request):
    q = (request.GET.get('q') or '').strip()

    raw_section = (request.GET.get('section') or '').strip()
    section_obj = None
    section_id_str = ''
    if raw_section.isdigit():
        section_obj = Section.objects.filter(pk=int(raw_section), coordinator=request.user).first()
        if section_obj:
            section_id_str = str(section_obj.pk)

    raw_status = (request.GET.get('status') or '').strip().lower()
    status_val = raw_status if raw_status in ALLOWED_STATUS_FILTERS else ''

    raw_sort = (request.GET.get('sort') or 'name').strip().lower()
    sort_val = raw_sort if raw_sort in ALLOWED_SORTS else 'name'

    return {
        'q': q,
        'section_obj': section_obj,
        'section_id': section_id_str,
        'status': status_val,
        'sort': sort_val,
    }


@coordinator_required
@require_GET
def dashboard_view(request):
    """School overview: stat tiles, Needs attention list (up to 8), and section cards."""
    profile = getattr(request.user, 'profile', None)
    stats = overview_stats(request.user)
    terms = sorted({s.term for s in stats['sections'] if s.term})
    term_label = ', '.join(terms) if terms else 'OJT 2026'

    return render(request, 'school_admin/dashboard.html', {
        'profile': profile,
        'stats': stats,
        'term_label': term_label,
        'active_tab': 'overview',
    })


@coordinator_required
@require_GET
def students_view(request):
    """Coordinator student roster with search, section/status filters, sort, and 20-per-page pagination."""
    profile = getattr(request.user, 'profile', None)
    filters = _parse_student_filters(request)

    rows = roster(
        request.user,
        section=filters['section_obj'],
        query=filters['q'],
        status=filters['status'] or None,
        sort=filters['sort'],
    )
    paginator = Paginator(rows, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    sections = list(sections_for_coordinator(request.user))

    return render(request, 'school_admin/students.html', {
        'profile': profile,
        'page_obj': page_obj,
        'sections': sections,
        'q': filters['q'],
        'selected_section': filters['section_id'],
        'selected_status': filters['status'],
        'selected_sort': filters['sort'],
        'active_tab': 'students',
    })


@coordinator_required
@require_GET
def students_export_view(request):
    """Export filtered visible student roster as CSV (no emails or photos)."""
    filters = _parse_student_filters(request)
    rows = roster(
        request.user,
        section=filters['section_obj'],
        query=filters['q'],
        status=filters['status'] or None,
        sort=filters['sort'],
    )
    today = timezone.localdate()
    record_audit(request.user, 'export_roster')

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="roster-{today:%Y-%m-%d}.csv"'
    response.write('\ufeff')

    writer = csv.writer(response)
    writer.writerow([
        'Name',
        'Student ID',
        'Course',
        'Section',
        'Company',
        'Supervisor',
        'Logged Hours',
        'Approved Hours',
        'Required Hours',
        'Percent',
        'Pace Status',
        'Pending Verifications',
        'Last Log Date',
    ])
    for r in rows:
        writer.writerow([
            escape_csv_cell(r['full_name']),
            escape_csv_cell(r['student_id']),
            escape_csv_cell(r['course']),
            escape_csv_cell(r['section_name']),
            escape_csv_cell(r['company']),
            escape_csv_cell(r['supervisor_name']),
            escape_csv_cell(f"{r['logged_hours']:.2f}"),
            escape_csv_cell(f"{r['approved_hours']:.2f}"),
            escape_csv_cell(f"{r['required_hours']:.2f}"),
            escape_csv_cell(f"{r['percent']}%"),
            escape_csv_cell(r['pace_status']),
            escape_csv_cell(r['pending_verifications']),
            escape_csv_cell(r['last_log_date'].isoformat() if r['last_log_date'] else ''),
        ])

    return response


@coordinator_required
def sections_view(request):
    """List coordinator's sections and handle new section creation."""
    profile = getattr(request.user, 'profile', None)

    if request.method == 'POST':
        form = SectionForm(request.POST)
        if form.is_valid():
            sec = create_section(
                request.user,
                name=form.cleaned_data['name'],
                term=form.cleaned_data['term'],
            )
            messages.success(request, f'Created section "{sec.name}" (invite code: {sec.invite_code}).')
            return redirect('school_admin:section_detail', pk=sec.pk)
    else:
        form = SectionForm()

    sections = list(sections_for_coordinator(request.user))
    return render(request, 'school_admin/sections.html', {
        'profile': profile,
        'sections': sections,
        'form': form,
        'active_tab': 'sections',
    })


@coordinator_required
@require_GET
def section_detail_view(request, pk):
    """Section detail with large readonly invite code, copy, regenerate, and active toggle."""
    profile = getattr(request.user, 'profile', None)
    section = get_object_or_404(Section, pk=pk, coordinator=request.user)
    student_count = section.students.filter(share_with_school=True).count()
    return render(request, 'school_admin/section_detail.html', {
        'profile': profile,
        'section': section,
        'student_count': student_count,
        'active_tab': 'sections',
    })


@coordinator_required
@require_POST
def section_regenerate_view(request, pk):
    section = get_object_or_404(Section, pk=pk, coordinator=request.user)
    new_code = regenerate_section_code(section)
    messages.success(request, f'Generated new invite code: {new_code}. The old code no longer works.')
    return redirect('school_admin:section_detail', pk=section.pk)


@coordinator_required
@require_POST
def section_toggle_view(request, pk):
    section = get_object_or_404(Section, pk=pk, coordinator=request.user)
    is_active = toggle_section_active(section)
    state_label = 'activated' if is_active else 'deactivated'
    messages.success(request, f'Section "{section.name}" {state_label}.')
    return redirect('school_admin:section_detail', pk=section.pk)


@coordinator_required
@require_GET
def student_detail_view(request, profile_id):
    """Read-only coordinator view of a single consenting student's progress and logs."""
    profile = getattr(request.user, 'profile', None)
    data = student_detail_data(request.user, profile_id)
    if data is None:
        raise Http404('Student not found')

    record_audit(request.user, 'view_student', student=data['student_user'])

    paginator = Paginator(data['logs_qs'], 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'school_admin/student_detail.html', {
        'profile': profile,
        'detail': data,
        'page_obj': page_obj,
        'active_tab': 'students',
    })


@coordinator_required
@require_POST
def student_report_view(request, profile_id):
    """Generate and return an approved-only, note-free PDF report for a visible student."""
    data = student_detail_data(request.user, profile_id)
    if data is None:
        raise Http404('Student not found')

    placement = data['placement']
    if placement is None:
        messages.error(request, 'This student has no active OJT placement yet.')
        return redirect('school_admin:student_detail', profile_id=profile_id)

    pdf_bytes = build_coordinator_report_pdf(data['student_user'], placement)
    record_audit(request.user, 'download_report', student=data['student_user'])

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="coordinator-report-{profile_id}.pdf"'
    return response
