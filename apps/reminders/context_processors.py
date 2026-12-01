from .models import Reminder


def unread_reminders(request):
    """Provide unread_reminders_count with one cheap COUNT query for authenticated users."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {'unread_reminders_count': 0}
    return {
        'unread_reminders_count': Reminder.objects.filter(user=user, is_read=False).count(),
    }
