import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.placement.models import OJTPlacement
from apps.reminders.models import Reminder
from apps.reports.models import Report
from apps.time_log.models import TimeLog


class CrossUserIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username='iso_a', password='Password123!')
        self.user_b = User.objects.create_user(username='iso_b', password='Password123!')

        start = datetime.date(2026, 9, 1)
        end = datetime.date(2026, 12, 31)

        self.placement_a = OJTPlacement.objects.create(
            user=self.user_a,
            company_name='Alpha Corp',
            company_address='1 Alpha St',
            supervisor_name='Sup Alpha',
            supervisor_email='sup@alpha.example',
            required_hours=Decimal('480.00'),
            start_date=start,
            end_date=end,
        )
        self.log_a = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=datetime.date(2026, 9, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        self.reminder_a = Reminder.objects.create(
            user=self.user_a,
            reminder_type='daily_reminder',
            message='Alpha reminder',
        )
        self.report_a = Report.objects.create(
            placement=self.placement_a,
            file_path='report-1.pdf',
            total_hours_included=Decimal('8.00'),
        )

    def test_user_b_gets_404_on_all_user_a_id_urls(self):
        self.client.force_login(self.user_b)

        get_urls = [
            reverse('placement:edit', args=[self.placement_a.pk]),
            reverse('time_log:edit', args=[self.log_a.pk]),
            reverse('reports:download', args=[self.report_a.pk]),
        ]
        for url in get_urls:
            with self.subTest(method='GET', url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

        post_urls = [
            reverse('placement:edit', args=[self.placement_a.pk]),
            reverse('time_log:edit', args=[self.log_a.pk]),
            reverse('time_log:delete', args=[self.log_a.pk]),
            reverse('verification:request', args=[self.log_a.pk]),
            reverse('verification:resend', args=[self.log_a.pk]),
            reverse('verification:cancel', args=[self.log_a.pk]),
            reverse('reminders:mark_read', args=[self.reminder_a.pk]),
        ]
        for url in post_urls:
            with self.subTest(method='POST', url=url):
                self.assertEqual(self.client.post(url).status_code, 404)
