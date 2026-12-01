from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.reminders.services import email_notifications_enabled, generate_daily_reminders


class Command(BaseCommand):
    help = 'Generate daily OJT reminders and email users who have email notifications enabled.'

    def handle(self, *args, **options):
        today = timezone.localdate()
        users = (
            User.objects
            .filter(is_active=True, placements__isnull=False)
            .distinct()
            .order_by('id')
        )

        users_checked = 0
        reminders_created = 0
        emails_sent = 0

        for user in users:
            users_checked += 1
            created = generate_daily_reminders(user, today=today)
            reminders_created += len(created)

            if created and user.email and email_notifications_enabled(user):
                lines = [
                    f"Hello {user.first_name or user.username},",
                    "",
                    "You have new OJT reminders:",
                    "",
                ]
                for item in created:
                    lines.append(f"- {item.message}")
                lines.extend(["", "Log in to LogMyOJT to review your dashboard and time logs."])

                send_mail(
                    subject="LogMyOJT Daily Reminders",
                    message="\n".join(lines),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                )
                emails_sent += 1

        self.stdout.write(
            f"Checked {users_checked} user(s); created {reminders_created} reminder(s); sent {emails_sent} email(s)."
        )
