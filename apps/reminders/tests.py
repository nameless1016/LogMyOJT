import datetime
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, User
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.placement.models import OJTPlacement
from apps.reminders.context_processors import unread_reminders
from apps.reminders.models import Reminder
from apps.reminders.services import create_reminder, generate_daily_reminders
from apps.time_log.models import TimeLog
from apps.user_settings.models import UserSettings
from apps.verification.services import process_decision, request_approval


class RemindersTests(TestCase):
    def setUp(self):
        mail.outbox = []
        self.user = User.objects.create_user(
            username='rem_student',
            email='rem_student@example.com',
            password='Password123!',
            first_name='Ana',
            last_name='Reyes',
        )
        self.other_user = User.objects.create_user(
            username='rem_other',
            email='rem_other@example.com',
            password='Password123!',
        )
        # Monday 2026-11-30
        self.mon = datetime.date(2026, 11, 30)
        self.sat = datetime.date(2026, 12, 5)
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('400.00'),
            daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4',
            start_date=self.mon - timedelta(days=14),
            end_date=self.mon + timedelta(days=30),
        )

    def test_generate_daily_reminders_idempotent_per_date(self):
        today = timezone.localdate()
        self.placement.working_days = '0,1,2,3,4,5,6'
        self.placement.start_date = today - timedelta(days=14)
        self.placement.end_date = today + timedelta(days=30)
        self.placement.save()

        r1 = generate_daily_reminders(self.user, today=today, now_time=datetime.time(17, 0))
        self.assertTrue(any(r.reminder_type == 'daily_reminder' for r in r1))

        # Calling again on the same local date creates 0 duplicates
        r2 = generate_daily_reminders(self.user, today=today, now_time=datetime.time(18, 0))
        self.assertEqual(r2, [])
        self.assertEqual(Reminder.objects.filter(user=self.user, reminder_type='daily_reminder').count(), 1)

    def test_working_day_and_time_cutoff_logic(self):
        # Before 16:00 -> no daily_reminder
        before = generate_daily_reminders(self.user, today=self.mon, now_time=datetime.time(15, 59))
        self.assertFalse(any(r.reminder_type == 'daily_reminder' for r in before))

        # Saturday (not in working_days '0,1,2,3,4') after 16:00 -> no daily_reminder
        weekend = generate_daily_reminders(self.user, today=self.sat, now_time=datetime.time(17, 0))
        self.assertFalse(any(r.reminder_type == 'daily_reminder' for r in weekend))

    def test_missing_timeout_and_pace_alert_generated(self):
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.mon - timedelta(days=3),
            time_in=datetime.time(8, 0),
            time_out=None,
            hours_computed=Decimal('0.00'),
            status='pending',
        )
        # 400 hours left over ~23 working days => > 12 hrs/day => impossible -> pace_alert
        created = generate_daily_reminders(self.user, today=self.mon, now_time=datetime.time(10, 0))
        types = {r.reminder_type for r in created}
        self.assertIn('missing_timeout', types)
        self.assertIn('pace_alert', types)

    def test_context_processor_unread_count(self):
        rf = RequestFactory()
        anon_req = rf.get('/')
        anon_req.user = AnonymousUser()
        self.assertEqual(unread_reminders(anon_req)['unread_reminders_count'], 0)

        create_reminder(self.user, 'pace_alert', 'Behind pace')
        create_reminder(self.user, 'daily_reminder', 'Log hours')
        read_r = create_reminder(self.user, 'approval_update', 'Approved')
        read_r.is_read = True
        read_r.save(update_fields=['is_read'])

        auth_req = rf.get('/')
        auth_req.user = self.user
        with self.assertNumQueries(1):
            ctx = unread_reminders(auth_req)
        self.assertEqual(ctx['unread_reminders_count'], 2)

    def test_owner_isolation_on_mark_read_and_mark_all_read(self):
        own = create_reminder(self.user, 'daily_reminder', 'Own reminder')
        other = create_reminder(self.other_user, 'daily_reminder', 'Other reminder')

        self.client.force_login(self.user)
        # Cannot mark another user's reminder
        resp_404 = self.client.post(reverse('reminders:mark_read', args=[other.pk]))
        self.assertEqual(resp_404.status_code, 404)
        other.refresh_from_db()
        self.assertFalse(other.is_read)

        # Mark own reminder read
        resp_ok = self.client.post(reverse('reminders:mark_read', args=[own.pk]))
        self.assertRedirects(resp_ok, reverse('reminders:list'))
        own.refresh_from_db()
        self.assertTrue(own.is_read)

        # Mark all read only affects own reminders
        own2 = create_reminder(self.user, 'pace_alert', 'Own alert')
        self.client.post(reverse('reminders:mark_all_read'))
        own2.refresh_from_db()
        other.refresh_from_db()
        self.assertTrue(own2.is_read)
        self.assertFalse(other.is_read)

    def test_send_reminders_command_respects_email_toggle_and_prints_counts(self):
        today = timezone.localdate()
        self.placement.working_days = '0,1,2,3,4,5,6'
        self.placement.start_date = today - timedelta(days=14)
        self.placement.end_date = today + timedelta(days=30)
        self.placement.save()

        # Set email_notifications=False -> reminder created, no email sent
        UserSettings.objects.create(user=self.user, email_notifications=False)
        out1 = StringIO()
        call_command('send_reminders', stdout=out1)
        self.assertIn('Checked 1 user(s); created ', out1.getvalue())
        self.assertIn('sent 0 email(s).', out1.getvalue())
        self.assertEqual(len(mail.outbox), 0)

        # Clear reminders and enable email_notifications=True -> reminder created AND email sent
        Reminder.objects.all().delete()
        UserSettings.objects.filter(user=self.user).update(email_notifications=True)
        out2 = StringIO()
        call_command('send_reminders', stdout=out2)
        self.assertIn('Checked 1 user(s); created ', out2.getvalue())
        self.assertIn('sent 1 email(s).', out2.getvalue())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['rem_student@example.com'])

    def test_approval_update_email_respects_email_notifications_toggle(self):
        log = TimeLog.objects.create(
            placement=self.placement,
            log_date=self.mon - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        UserSettings.objects.create(user=self.user, email_notifications=False)
        v = request_approval(log)
        mail.outbox = []

        process_decision(v.verification_code, 'approved')
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Reminder.objects.filter(user=self.user, reminder_type='approval_update').exists())

    def test_bell_badge_renders_unread_count_on_dashboard(self):
        create_reminder(self.user, 'pace_alert', 'Behind pace')
        self.client.force_login(self.user)
        resp = self.client.get(reverse('home:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'nav-bell-badge')
