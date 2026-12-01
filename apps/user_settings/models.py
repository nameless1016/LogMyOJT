import datetime
from django.contrib.auth.models import User
from django.db import models


class UserSettings(models.Model):
    """
    Settings feature's own data — preferences that belong to the
    Settings screen, not mixed into Profile or Home.
    """
    TIME_FORMAT_CHOICES = [
        ('12h', '12-hour'),
        ('24h', '24-hour'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='settings')
    dark_mode = models.BooleanField(default=False)
    email_notifications = models.BooleanField(default=True)
    reminder_time = models.TimeField(default=datetime.time(17, 0))
    in_app_reminders = models.BooleanField(default=True)
    default_break_minutes = models.PositiveSmallIntegerField(default=0)
    time_format = models.CharField(max_length=3, choices=TIME_FORMAT_CHOICES, default='12h')

    class Meta:
        db_table = 'user_settings'

    def __str__(self):
        return f"Settings for {self.user.username}"
