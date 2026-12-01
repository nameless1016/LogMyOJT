from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from apps.school_admin.services import set_coordinator_role


class Command(BaseCommand):
    help = 'Promote an existing user to school coordinator (or --revoke to demote to student).'

    def add_arguments(self, parser):
        parser.add_argument('username', type=str, help='Username of the user to promote or demote')
        parser.add_argument(
            '--revoke',
            action='store_true',
            help='Demote the user back to student role.',
        )

    def handle(self, *args, **options):
        username = options['username'].strip()
        revoke = options['revoke']

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            raise CommandError(f"User '{username}' does not exist.")

        set_coordinator_role(user, is_coord=not revoke)
        if revoke:
            self.stdout.write(self.style.SUCCESS(f"Revoked coordinator role for '{username}' (now student)."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Promoted '{username}' to coordinator."))
