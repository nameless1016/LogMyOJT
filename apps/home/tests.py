import datetime
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.placement.models import OJTPlacement
from apps.time_log.models import TimeLog
from apps.time_log.selectors import totals_for_placement


class DashboardTotalsAndPaceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='dashuser',
            password='Password123!',
            first_name='Juan',
            last_name='Cruz',
        )
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('100.00'),
            daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4,5,6',
            start_date=self.today - timedelta(days=5),
            end_date=self.today + timedelta(days=20),
        )

    def test_totals_and_dashboard_tiles_match_hand_calculation(self):
        # Create logs: 8h approved, 8h pending, 4h rejected, plus 1 open log (0h)
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - timedelta(days=3),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='approved',
        )
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - timedelta(days=2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(12, 0),
            break_minutes=0,
            hours_computed=Decimal('4.00'),
            status='rejected',
        )
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today,
            time_in=datetime.time(8, 0),
            time_out=None,
            hours_computed=Decimal('0.00'),
            status='pending',
        )

        totals = totals_for_placement(self.placement)
        self.assertEqual(totals['logged_total'], Decimal('20.00'))
        self.assertEqual(totals['approved_total'], Decimal('8.00'))
        self.assertEqual(totals['pending_total'], Decimal('8.00'))
        self.assertEqual(totals['rejected_total'], Decimal('4.00'))
        self.assertEqual(totals['pending_count'], 1)

        resp = self.client.get(reverse('home:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['stats']['logged_total'], Decimal('20.00'))
        self.assertEqual(resp.context['stats']['approved_total'], Decimal('8.00'))
        self.assertEqual(resp.context['stats']['pending_total'], Decimal('8.00'))
        self.assertEqual(resp.context['stats']['hours_remaining'], Decimal('80.00'))
        self.assertEqual(resp.context['stats']['progress_percent'], Decimal('20.0'))
        self.assertContains(resp, 'role="progressbar"')
        self.assertContains(resp, 'Request approval for 1 pending')
        self.assertContains(resp, 'Generate report')

    def test_pace_banner_changes_with_placement_data(self):
        # Scenario 1: on_track (80 remaining over 21 days -> ~3.81 hrs/day <= 8)
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('20.00'),
            status='approved',
        )
        resp1 = self.client.get(reverse('home:home'))
        self.assertEqual(resp1.context['pace']['status'], 'on_track')
        self.assertContains(resp1, 'pace-on_track')

        # Scenario 2: behind (shorten end_date to today+4 => 5 days left, 80/5 = 16 -> impossible;
        # use required_hours=70 => 50/5 = 10 hrs/day > 8 * 1.25? 8*1.25=10, so use 75 => 55/5 = 11 -> behind)
        self.placement.end_date = self.today + timedelta(days=4)
        self.placement.required_hours = Decimal('75.00')
        self.placement.save()
        resp2 = self.client.get(reverse('home:home'))
        self.assertEqual(resp2.context['pace']['status'], 'behind')
        self.assertContains(resp2, 'pace-behind')

        # Scenario 3: completed
        self.placement.required_hours = Decimal('20.00')
        self.placement.save()
        resp3 = self.client.get(reverse('home:home'))
        self.assertEqual(resp3.context['pace']['status'], 'completed')
        self.assertContains(resp3, 'pace-completed')


class WholeAppPolishTests(TestCase):
    def test_error_templates_render_without_authenticated_user(self):
        from django.template.loader import render_to_string

        for template_name, expected_text in [
            ('400.html', 'Bad request'),
            ('403.html', 'Access denied'),
            ('404.html', 'Page not found'),
            ('500.html', 'Something went wrong'),
        ]:
            with self.subTest(template=template_name):
                rendered = render_to_string(template_name)
                self.assertIn(expected_text, rendered)
                self.assertIn('· LogMyOJT', rendered)
                self.assertIn('favicon.svg', rendered)

    def test_auth_and_app_pages_include_accessibility_and_assets(self):
        for url_name in ('login:login', 'register:register'):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'skip-link')
            self.assertContains(resp, 'id="main-content"')
            self.assertContains(resp, 'theme.js')
            self.assertContains(resp, 'forms.js')
            self.assertContains(resp, 'btn-toggle-password')
            self.assertContains(resp, 'favicon.svg')
            self.assertContains(resp, '· LogMyOJT')

        user = User.objects.create_user(username='polish_u', password='Password123!')
        self.client.force_login(user)
        for url_name in ('home:home', 'time_log:history', 'summary:index', 'reports:index', 'reminders:list', 'profile:profile', 'user_settings:settings'):
            with self.subTest(url_name=url_name):
                resp = self.client.get(reverse(url_name))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'skip-link')
                self.assertContains(resp, '<main id="main-content"')
                self.assertContains(resp, 'aria-current="page"' if url_name in ('home:home', 'time_log:history', 'summary:index', 'reports:index') else 'LOG·MY·OJT')

    def test_healthz_and_send_test_email_and_site_url(self):
        from io import StringIO
        from django.core import mail
        from django.core.management import call_command
        from django.test import override_settings

        resp = self.client.get('/healthz/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b'ok')
        self.assertEqual(resp['Content-Type'], 'text/plain')

        mail.outbox = []
        out = StringIO()
        with override_settings(SITE_URL='https://logmyojt.example.com'):
            call_command('send_test_email', 'qa@example.com', stdout=out)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('https://logmyojt.example.com', mail.outbox[0].body)
        self.assertIn('Test email sent to qa@example.com.', out.getvalue())

