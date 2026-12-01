from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from apps.user_profile.models import Profile
from .permissions import is_coordinator
from .services import SectionJoinError, join_section, leave_section, set_sharing

JOIN_RATE_LIMIT = 10
JOIN_RATE_PERIOD = 3600


def _check_join_rate_limit(user_id):
    key = f'ratelimit_section_join_{user_id}'
    count = cache.get(key)
    if count is None:
        cache.set(key, 1, timeout=JOIN_RATE_PERIOD)
        return True
    if count >= JOIN_RATE_LIMIT:
        return False
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, count + 1, timeout=JOIN_RATE_PERIOD)
    return True


@login_required(login_url='login:login')
@require_POST
def join_section_view(request):
    if is_coordinator(request.user):
        messages.error(request, 'Coordinator accounts cannot join a section as a student.')
        return redirect('school_admin:dashboard')

    if not _check_join_rate_limit(request.user.pk):
        messages.error(request, 'Too many join attempts. Please wait an hour and try again.')
        return redirect('user_settings:settings')

    profile, _ = Profile.objects.get_or_create(user=request.user)
    invite_code = request.POST.get('invite_code', '')
    consent = request.POST.get('consent') == 'on'

    try:
        section = join_section(profile, invite_code=invite_code, consent=consent)
        messages.success(request, f'Joined section "{section.name}" ({section.term}).')
    except SectionJoinError as exc:
        messages.error(request, str(exc))

    return redirect('user_settings:settings')


@login_required(login_url='login:login')
@require_POST
def leave_section_view(request):
    if is_coordinator(request.user):
        messages.error(request, 'Coordinator accounts cannot leave a student section.')
        return redirect('school_admin:dashboard')

    profile, _ = Profile.objects.get_or_create(user=request.user)
    try:
        leave_section(profile)
        messages.success(request, 'You have left the section and stopped sharing your progress.')
    except SectionJoinError as exc:
        messages.error(request, str(exc))

    return redirect('user_settings:settings')


@login_required(login_url='login:login')
@require_POST
def toggle_sharing_view(request):
    if is_coordinator(request.user):
        messages.error(request, 'Coordinator accounts cannot change student sharing.')
        return redirect('school_admin:dashboard')

    profile, _ = Profile.objects.get_or_create(user=request.user)
    enabled = request.POST.get('share_with_school') == 'on'

    try:
        new_state = set_sharing(profile, enabled)
        if new_state:
            messages.success(request, 'Progress sharing with your coordinator is now ON.')
        else:
            messages.info(request, 'Progress sharing with your coordinator is now OFF.')
    except SectionJoinError as exc:
        messages.error(request, str(exc))

    return redirect('user_settings:settings')
