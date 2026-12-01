import datetime
from datetime import timedelta
from decimal import Decimal
import tempfile
import time

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.placement.models import OJTPlacement
from apps.reports.models import Report
from apps.reports.services import build_report_pdf, get_report_logs_and_totals
from apps.time_log.models import ActivityNote, TimeLog
from apps.user_profile.models import Profile


class ReportsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='rep_student',
            email='rep_student@example.com',
            password='Password123!',
            first_name='José',
            last_name='Peña',
        )
        self.other_user = User.objects.create_user(
            username='rep_other',
            email='rep_other@example.com',
            password='Password123!',
        )
        Profile.objects.create(
            user=self.user,
            full_name='José Peña',
            student_id='2023-00456',
            course='BS Computer Science',
            school='State University',
        )
        self.start = datetime.date(2026, 9, 1)
        self.end = datetime.date(2026, 12, 31)
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech & Solutions',
            company_address='123 Rizal Ave, Manila',
            supervisor_name='Engr. María Santos',
            supervisor_email='maria@acme.example',
            required_hours=Decimal('480.00'),
            daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4',
            start_date=self.start,
            end_date=self.end,
        )
        self.other_placement = OJTPlacement.objects.create(
            user=self.other_user,
            company_name='Beta Corp',
            company_address='456 Ayala Ave',
            supervisor_name='Engr. Jose',
            supervisor_email='jose@beta.example',
            required_hours=Decimal('480.00'),
            start_date=self.start,
            end_date=self.end,
        )

        self.log_approved = TimeLog.objects.create(
            placement=self.placement,
            log_date=datetime.date(2026, 9, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='approved',
        )
        ActivityNote.objects.create(
            time_log=self.log_approved,
            description='Implemented API endpoints & wrote integration tests. ' * 15,
        )

        self.log_pending = TimeLog.objects.create(
            placement=self.placement,
            log_date=datetime.date(2026, 9, 3),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(12, 30),
            break_minutes=0,
            hours_computed=Decimal('4.50'),
            status='pending',
        )
        ActivityNote.objects.create(time_log=self.log_pending, description='Database indexing.')

    def test_build_report_pdf_unicode_and_long_notes(self):
        pdf_bytes = build_report_pdf(
            user=self.user,
            placement=self.placement,
            start=self.start,
            end=self.end,
            only_approved=False,
            include_notes=True,
        )
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertGreater(len(pdf_bytes), 1500)

    def test_totals_match_db_and_only_approved_filter(self):
        logs_all, totals_all = get_report_logs_and_totals(
            self.placement, self.start, self.end, only_approved=False
        )
        self.assertEqual(len(logs_all), 2)
        self.assertEqual(totals_all['logged'], Decimal('12.50'))
        self.assertEqual(totals_all['approved'], Decimal('8.00'))
        self.assertEqual(totals_all['pending'], Decimal('4.50'))

        logs_app, totals_app = get_report_logs_and_totals(
            self.placement, self.start, self.end, only_approved=True
        )
        self.assertEqual(len(logs_app), 1)
        self.assertEqual(totals_app['logged'], Decimal('8.00'))
        self.assertEqual(totals_app['approved'], Decimal('8.00'))
        self.assertEqual(totals_app['pending'], Decimal('0.00'))

    def test_generate_and_download_pdf_with_ownership_404(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.user)
                resp = self.client.post(
                    reverse('reports:generate'),
                    {
                        'start_date': '2026-09-01',
                        'end_date': '2026-09-30',
                        'only_approved': 'on',
                        'include_notes': 'on',
                    },
                )
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp['Content-Type'], 'application/pdf')
                self.assertTrue(resp.content.startswith(b'%PDF'))

                report = Report.objects.get(placement=self.placement)
                self.assertEqual(report.total_hours_included, Decimal('8.00'))
                self.assertEqual(report.file_path, f'report-{report.pk}.pdf')

                # Owner can download
                dl_resp = self.client.get(reverse('reports:download', args=[report.pk]))
                self.assertEqual(dl_resp.status_code, 200)
                self.assertTrue(dl_resp.content.startswith(b'%PDF'))

                # Another user gets 404
                self.client.force_login(self.other_user)
                other_resp = self.client.get(reverse('reports:download', args=[report.pk]))
                self.assertEqual(other_resp.status_code, 404)

    def test_empty_range_shows_message_instead_of_pdf(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('reports:generate'),
            {
                'start_date': '2026-10-01',
                'end_date': '2026-10-15',
                'include_notes': 'on',
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'No time logs found in the selected date range.')
        self.assertEqual(Report.objects.count(), 0)

    def test_out_of_placement_range_validation(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('reports:generate'),
            {
                'start_date': '2026-08-01',
                'end_date': '2026-09-30',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Date range must fall within your placement dates')

    def test_70_entries_generate_under_5_seconds(self):
        base_date = datetime.date(2026, 9, 10)
        logs = []
        for i in range(70):
            logs.append(TimeLog(
                placement=self.placement,
                log_date=base_date + timedelta(days=i),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                break_minutes=60,
                hours_computed=Decimal('8.00'),
                status='approved',
            ))
        TimeLog.objects.bulk_create(logs)

        t0 = time.monotonic()
        pdf_bytes = build_report_pdf(
            user=self.user,
            placement=self.placement,
            start=self.start,
            end=self.end,
            only_approved=False,
            include_notes=True,
        )
        elapsed = time.monotonic() - t0
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertLess(elapsed, 5.0)
