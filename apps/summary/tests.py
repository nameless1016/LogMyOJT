import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.placement.models import OJTPlacement
from apps.reports.models import ProgressSummary
from apps.summary.services import build_periods, escape_csv_cell, month_range, week_range
from apps.time_log.models import TimeLog


class SummaryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='sum_student',
            password='Password123!',
            first_name='Ana',
            last_name='Cruz',
        )
        self.other_user = User.objects.create_user(
            username='sum_other',
            password='Password123!',
            first_name='Ben',
            last_name='Lim',
        )

    def test_week_and_month_range_boundaries(self):
        # Week crossing month boundary: Wed 2026-04-01 -> Mon 2026-03-30 .. Sun 2026-04-05
        self.assertEqual(
            week_range(datetime.date(2026, 4, 1)),
            (datetime.date(2026, 3, 30), datetime.date(2026, 4, 5)),
        )
        # Week crossing year change: Thu 2026-01-01 -> Mon 2025-12-29 .. Sun 2026-01-04
        self.assertEqual(
            week_range(datetime.date(2026, 1, 1)),
            (datetime.date(2025, 12, 29), datetime.date(2026, 1, 4)),
        )
        # Leap day 2028-02-29
        self.assertEqual(
            month_range(datetime.date(2028, 2, 15)),
            (datetime.date(2028, 2, 1), datetime.date(2028, 2, 29)),
        )
        self.assertEqual(
            week_range(datetime.date(2028, 2, 29)),
            (datetime.date(2028, 2, 28), datetime.date(2028, 3, 5)),
        )

    def test_zero_log_periods_and_exact_totals(self):
        placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('400.00'),
            daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4',
            start_date=datetime.date(2026, 10, 5),   # Monday
            end_date=datetime.date(2026, 11, 30),
        )
        # Week 1 (Oct 5..Oct 11): 8.00 approved + 4.50 pending = 12.50
        TimeLog.objects.create(
            placement=placement,
            log_date=datetime.date(2026, 10, 5),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='approved',
        )
        TimeLog.objects.create(
            placement=placement,
            log_date=datetime.date(2026, 10, 6),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(12, 30),
            break_minutes=0,
            hours_computed=Decimal('4.50'),
            status='pending',
        )
        # Week 2 (Oct 12..Oct 18): zero logs
        # Week 3 (Oct 19..Oct 25): 6.00 approved + 1 open log (ignored)
        TimeLog.objects.create(
            placement=placement,
            log_date=datetime.date(2026, 10, 19),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(14, 0),
            break_minutes=0,
            hours_computed=Decimal('6.00'),
            status='approved',
        )
        TimeLog.objects.create(
            placement=placement,
            log_date=datetime.date(2026, 10, 20),
            time_in=datetime.time(8, 0),
            time_out=None,
            hours_computed=Decimal('0.00'),
            status='pending',
        )

        weekly = build_periods(placement, 'WEEKLY', today=datetime.date(2026, 10, 25))
        self.assertEqual(len(weekly), 3)
        self.assertEqual(weekly[0]['total_hours'], Decimal('12.50'))
        self.assertEqual(weekly[0]['approved_hours'], Decimal('8.00'))
        self.assertEqual(weekly[0]['pending_hours'], Decimal('4.50'))
        self.assertEqual(weekly[0]['days_worked'], 2)
        self.assertEqual(weekly[0]['avg_hours_per_day'], Decimal('6.25'))
        self.assertEqual(weekly[0]['target_hours'], Decimal('40.00'))

        self.assertEqual(weekly[1]['total_hours'], Decimal('0.00'))
        self.assertEqual(weekly[1]['days_worked'], 0)
        self.assertEqual(weekly[2]['total_hours'], Decimal('6.00'))
        self.assertEqual(sum(p['total_hours'] for p in weekly), Decimal('18.50'))

        monthly = build_periods(placement, 'MONTHLY', today=datetime.date(2026, 11, 10))
        self.assertEqual(len(monthly), 2)
        self.assertEqual(monthly[0]['total_hours'], Decimal('18.50'))
        self.assertEqual(monthly[1]['total_hours'], Decimal('0.00'))

    def test_update_or_create_does_not_duplicate_progress_summary_rows(self):
        placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('100.00'),
            start_date=datetime.date(2026, 11, 2),
            end_date=datetime.date(2026, 12, 20),
        )
        self.client.force_login(self.user)
        resp1 = self.client.get(reverse('summary:index') + '?view=weekly')
        self.assertEqual(resp1.status_code, 200)
        count1 = ProgressSummary.objects.filter(placement=placement, period_type='WEEKLY').count()
        self.assertGreater(count1, 0)

        resp2 = self.client.get(reverse('summary:index') + '?view=weekly')
        self.assertEqual(resp2.status_code, 200)
        count2 = ProgressSummary.objects.filter(placement=placement, period_type='WEEKLY').count()
        self.assertEqual(count1, count2)

    def test_csv_injection_escaping_and_ownership_isolation(self):
        self.assertEqual(escape_csv_cell('=CMD()'), "'=CMD()")
        self.assertEqual(escape_csv_cell('+1+1'), "'+1+1")
        self.assertEqual(escape_csv_cell('-10'), "'-10")
        self.assertEqual(escape_csv_cell('@SUM(A1)'), "'@SUM(A1)")
        self.assertEqual(escape_csv_cell('Acme Tech'), 'Acme Tech')

        OJTPlacement.objects.create(
            user=self.user,
            company_name='=EVIL_FORMULA()',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('100.00'),
            start_date=datetime.date(2026, 11, 2),
            end_date=datetime.date(2026, 12, 20),
        )
        OJTPlacement.objects.create(
            user=self.other_user,
            company_name='Secret Other Corp',
            company_address='456 Ayala Ave',
            supervisor_name='Engr. Jose',
            supervisor_email='jose@other.example',
            required_hours=Decimal('100.00'),
            start_date=datetime.date(2026, 11, 2),
            end_date=datetime.date(2026, 12, 20),
        )

        self.client.force_login(self.user)
        csv_resp = self.client.get(reverse('summary:export_csv') + '?view=monthly')
        self.assertEqual(csv_resp.status_code, 200)
        body = csv_resp.content.decode('utf-8-sig')
        self.assertIn("'=EVIL_FORMULA()", body)
        self.assertNotIn('Secret Other Corp', body)

        summary_resp = self.client.get(reverse('summary:index') + '?view=invalid')
        self.assertEqual(summary_resp.status_code, 200)
        self.assertNotContains(summary_resp, 'Secret Other Corp')
