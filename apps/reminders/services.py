from .models import Reminder


def create_reminder(user, reminder_type, message):
    """Create a Reminder notification for the given user."""
    return Reminder.objects.create(
        user=user,
        reminder_type=reminder_type,
        message=message[:255],
    )
