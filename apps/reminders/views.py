from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import Reminder

TARGET_URL_MAP = {
    'daily_reminder': ('time_log:create', 'Log hours'),
    'missing_timeout': ('time_log:history', 'Fix open log'),
    'pace_alert': ('home:home', 'View dashboard'),
    'approval_update': ('time_log:history', 'View time logs'),
}


@login_required(login_url='login:login')
def reminder_list(request):
    """Display all reminders for the logged-in student with action links."""
    reminders = list(Reminder.objects.filter(user=request.user).order_by('is_read', '-sent_at'))
    for item in reminders:
        url_name, label = TARGET_URL_MAP.get(item.reminder_type, ('home:home', 'Open'))
        item.target_url = reverse(url_name)
        item.target_label = label

    unread_count = sum(1 for item in reminders if not item.is_read)
    profile = getattr(request.user, 'profile', None)

    return render(request, 'reminders/list.html', {
        'reminders': reminders,
        'unread_count': unread_count,
        'profile': profile,
        'active_tab': 'reminders',
    })


@login_required(login_url='login:login')
@require_POST
def mark_read(request, pk):
    reminder = get_object_or_404(Reminder, pk=pk, user=request.user)
    if not reminder.is_read:
        reminder.is_read = True
        reminder.save(update_fields=['is_read'])
    return redirect('reminders:list')


@login_required(login_url='login:login')
@require_POST
def mark_all_read(request):
    updated = Reminder.objects.filter(user=request.user, is_read=False).update(is_read=True)
    if updated:
        messages.success(request, f'Marked {updated} reminder(s) as read.')
    return redirect('reminders:list')
