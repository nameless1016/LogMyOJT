import datetime
from datetime import timedelta
from decimal import Decimal
import secrets

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.placement.models import OJTPlacement
from apps.school_admin.models import Section
from apps.school_admin.services import set_coordinator_role
from apps.time_log.models import SupervisorVerification, TimeLog
from apps.user_profile.models import Profile


class Command(BaseCommand):
    help = 'Seed 1 demo coordinator, 1 section, and 6 consenting students with varied progress (DEBUG only).'

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Refusing to seed demo school data when DEBUG=False.')

        today = timezone.localdate()
        coord_password = secrets.token_urlsafe(12)

        with transaction.atomic():
            coord, _ = User.objects.get_or_create(
                username='coordinator',
                defaults={
                    'email': 'coordinator@school.local',
                    'first_name': 'Maria',
                    'last_name': 'Santos',
                },
            )
            coord.set_password(coord_password)
            coord.save(update_fields=['password'])
            set_coordinator_role(coord, is_coord=True)

            section, _ = Section.objects.get_or_create(
                coordinator=coord,
                name='BSCS 4A (Demo)',
                term='OJT 2026',
                defaults={'is_active': True},
            )

            specs = [
                {
                    'username': 'demo_completed',
                    'first_name': 'Ana',
                    'last_name': 'Reyes',
                    'student_id': '2023-1001',
                    'course': 'BSCS',
                    'company': 'Acme Tech',
                    'required': Decimal('16.00'),
                    'start_offset': -10,
                    'end_offset': 20,
                    'logs': [(1, Decimal('8.00'), 'approved'), (2, Decimal('8.00'), 'approved')],
                },
                {
                    'username': 'demo_ontrack',
                    'first_name': 'Ben',
                    'last_name': 'Cruz',
                    'student_id': '2023-1002',
                    'course': 'BSCS',
                    'company': 'Northstar Labs',
                    'required': Decimal('100.00'),
                    'start_offset': -5,
                    'end_offset': 30,
                    'logs': [(1, Decimal('8.00'), 'approved'), (2, Decimal('8.00'), 'pending')],
                },
                {
                    'username': 'demo_behind',
                    'first_name': 'Carla',
                    'last_name': 'Lim',
                    'student_id': '2023-1003',
                    'course': 'BSIT',
                    'company': 'CloudBridge Inc.',
                    'required': Decimal('96.00'),
                    'start_offset': -20,
                    'end_offset': 7,
                    'logs': [(1, Decimal('8.00'), 'approved')],
                },
                {
                    'username': 'demo_impossible',
                    'first_name': 'Dino',
                    'last_name': 'Tan',
                    'student_id': '2023-1004',
                    'course': 'BSIT',
                    'company': 'PixelWorks',
                    'required': Decimal('400.00'),
                    'start_offset': -20,
                    'end_offset': 5,
                    'logs': [(1, Decimal('8.00'), 'pending')],
                },
                {
                    'username': 'demo_inactive',
                    'first_name': 'Elena',
                    'last_name': 'Go',
                    'student_id': '2023-1005',
                    'course': 'BSCS',
                    'company': 'DataCore PH',
                    'required': Decimal('100.00'),
                    'start_offset': -20,
                    'end_offset': 30,
                    'logs': [(10, Decimal('8.00'), 'approved')],
                },
                {
                    'username': 'demo_noplacement',
                    'first_name': 'Felix',
                    'last_name': 'Diaz',
                    'student_id': '2023-1006',
                    'course': 'BSCS',
                    'company': None,
                    'required': Decimal('0.00'),
                    'start_offset': 0,
                    'end_offset': 0,
                    'logs': [],
                },
            ]

            for item in specs:
                stu, created = User.objects.get_or_create(
                    username=item['username'],
                    defaults={
                        'email': f"{item['username']}@school.local",
                        'first_name': item['first_name'],
                        'last_name': item['last_name'],
                    },
                )
                if created:
                    stu.set_password(secrets.token_urlsafe(12))
                    stu.save(update_fields=['password'])

                Profile.objects.update_or_create(
                    user=stu,
                    defaults={
                        'full_name': f"{item['first_name']} {item['last_name']}",
                        'student_id': item['student_id'],
                        'course': item['course'],
                        'role': 'student',
                        'section': section,
                        'share_with_school': True,
                    },
                )

                if item['company']:
                    placement, _ = OJTPlacement.objects.get_or_create(
                        user=stu,
                        company_name=item['company'],
                        defaults={
                            'company_address': '123 Innovation Ave',
                            'supervisor_name': 'Engr. Supervisor',
                            'supervisor_email': f"sup_{item['username']}@company.local",
                            'required_hours': item['required'],
                            'daily_hours': Decimal('8.00'),
                            'working_days': '0,1,2,3,4,5,6',
                            'start_date': today + timedelta(days=item['start_offset']),
                            'end_date': today + timedelta(days=item['end_offset']),
                        },
                    )
                    for days_ago, hrs, status in item['logs']:
                        log_date = today - timedelta(days=days_ago)
                        log, _ = TimeLog.objects.get_or_create(
                            placement=placement,
                            log_date=log_date,
                            defaults={
                                'time_in': datetime.time(8, 0),
                                'time_out': datetime.time(17, 0),
                                'break_minutes': 60,
                                'hours_computed': hrs,
                                'status': status,
                            },
                        )
                        if status == 'pending':
                            SupervisorVerification.objects.get_or_create(
                                time_log=log,
                                defaults={
                                    'verification_code': secrets.token_urlsafe(32),
                                    'decision': 'pending',
                                    'sent_at': timezone.now(),
                                    'expires_at': timezone.now() + timedelta(days=14),
                                },
                            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded school demo: coordinator='coordinator' password='{coord_password}' "
                f"section='{section.name}' (invite={section.invite_code}) with 6 students."
            )
        )
