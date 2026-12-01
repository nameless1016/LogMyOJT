import datetime
import json

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.placement.models import OJTPlacement
from apps.school_admin.permissions import is_coordinator
from apps.school_admin.selectors import recent_audit_logs_for_student
from apps.time_log.models import TimeLog
from apps.user_profile.models import Profile
from .models import UserSettings


@login_required(login_url='login:login')
def settings_view(request):
    """
    Settings feature — view and update the logged-in student's preferences.
    Supports both AJAX fetch toggle saves and standard form POST.
    """
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if request.method == 'POST':
        errors = []

        settings_obj.dark_mode = request.POST.get('dark_mode') == 'on'
        settings_obj.email_notifications = request.POST.get('email_notifications') == 'on'
        settings_obj.in_app_reminders = request.POST.get('in_app_reminders') == 'on'

        raw_time = (request.POST.get('reminder_time') or '').strip()
        if raw_time:
            try:
                parts = raw_time.split(':')
                settings_obj.reminder_time = datetime.time(int(parts[0]), int(parts[1]))
            except (ValueError, IndexError):
                errors.append('Please enter a valid reminder time (HH:MM).')

        raw_break = (request.POST.get('default_break_minutes') or '').strip()
        if raw_break != '':
            try:
                brk = int(raw_break)
                if brk < 0 or brk > 240:
                    errors.append('Default break minutes must be between 0 and 240.')
                else:
                    settings_obj.default_break_minutes = brk
            except ValueError:
                errors.append('Default break minutes must be a whole number.')

        raw_fmt = (request.POST.get('time_format') or '').strip()
        if raw_fmt:
            if raw_fmt not in ('12h', '24h'):
                errors.append('Time format must be 12h or 24h.')
            else:
                settings_obj.time_format = raw_fmt

        if errors:
            if is_ajax:
                return JsonResponse({'ok': False, 'error': errors[0]}, status=400)
            for err in errors:
                messages.error(request, err)
            return redirect('user_settings:settings')

        settings_obj.save()
        if is_ajax:
            return JsonResponse({'ok': True})
        messages.success(request, 'Settings saved successfully.')
        return redirect('user_settings:settings')

    profile = (
        Profile.objects
        .select_related('section', 'section__coordinator')
        .filter(user=request.user)
        .first()
    )
    is_coord = is_coordinator(request.user)
    recent_audits = [] if is_coord else recent_audit_logs_for_student(request.user, limit=10)
    return render(request, 'user_settings/settings.html', {
        'settings_obj': settings_obj,
        'profile': profile,
        'is_coord': is_coord,
        'recent_audits': recent_audits,
        'active_tab': 'settings',
    })


@login_required(login_url='login:login')
@require_GET
def export_data_view(request):
    """Export the logged-in user's profile, placements, logs, and notes as JSON."""
    user = request.user
    profile = getattr(user, 'profile', None)

    placements = list(OJTPlacement.objects.filter(user=user).order_by('created_at'))
    logs = list(
        TimeLog.objects
        .filter(placement__user=user)
        .select_related('activity_note', 'placement')
        .order_by('log_date', 'time_in')
    )

    payload = {
        'user': {
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'date_joined': user.date_joined.isoformat(),
        },
        'profile': {
            'full_name': profile.full_name if profile else '',
            'student_id': profile.student_id if profile else '',
            'course': profile.course if profile else '',
            'school': profile.school if profile else '',
            'bio': profile.bio if profile else '',
        },
        'placements': [
            {
                'id': p.pk,
                'company_name': p.company_name,
                'company_address': p.company_address,
                'supervisor_name': p.supervisor_name,
                'supervisor_email': p.supervisor_email,
                'supervisor_phone': p.supervisor_phone,
                'required_hours': str(p.required_hours),
                'daily_hours': str(p.daily_hours),
                'working_days': p.working_days,
                'start_date': p.start_date.isoformat(),
                'end_date': p.end_date.isoformat(),
            }
            for p in placements
        ],
        'time_logs': [
            {
                'id': log.pk,
                'placement_id': log.placement_id,
                'log_date': log.log_date.isoformat(),
                'time_in': log.time_in.strftime('%H:%M:%S'),
                'time_out': log.time_out.strftime('%H:%M:%S') if log.time_out else None,
                'break_minutes': log.break_minutes,
                'hours_computed': str(log.hours_computed),
                'status': log.status,
                'note': log.activity_note.description if hasattr(log, 'activity_note') else '',
            }
            for log in logs
        ],
    }

    response = HttpResponse(
        json.dumps(payload, indent=2),
        content_type='application/json; charset=utf-8',
    )
    response['Content-Disposition'] = 'attachment; filename="logmyojt_data.json"'
    return response


@login_required(login_url='login:login')
@require_POST
def delete_account_view(request):
    """Permanently delete the user account after password + 'DELETE' confirmation."""
    password = request.POST.get('password', '')
    confirm_text = (request.POST.get('confirm_delete') or '').strip()

    if not request.user.check_password(password):
        messages.error(request, 'Incorrect password. Account deletion was cancelled.')
        return redirect('user_settings:settings')

    if confirm_text != 'DELETE':
        messages.error(request, 'Please type DELETE in all caps to confirm account deletion.')
        return redirect('user_settings:settings')

    user = request.user
    profile = getattr(user, 'profile', None)
    if profile and profile.profile_image:
        try:
            if profile.profile_image.storage.exists(profile.profile_image.name):
                profile.profile_image.storage.delete(profile.profile_image.name)
        except Exception:
            pass

    logout(request)
    user.delete()
    messages.success(request, 'Your account and all associated data have been permanently deleted.')
    return redirect('login:login')
