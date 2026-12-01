from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Send a test email to verify SMTP / console email configuration.'

    def add_arguments(self, parser):
        parser.add_argument('address', type=str, help='Recipient email address')

    def handle(self, *args, **options):
        recipient = options['address'].strip()
        send_mail(
            subject='LogMyOJT Test Email',
            message=f'This is a test email from LogMyOJT ({settings.SITE_URL}).',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
        )
        self.stdout.write(self.style.SUCCESS(f'Test email sent to {recipient}.'))
