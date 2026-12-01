import datetime
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.placement.forms import PlacementForm
from apps.placement.models import OJTPlacement
from apps.time_log.models import TimeLog


class PlacementFormTests(TestCase):
    def _valid_data(self, **overrides):
        data = {
            'company_name': '  Acme Tech Solutions  ',
            'company_address': '  123 Tech Park  ',
            'supervisor_name': '  Engr. Maria Santos  ',
            'supervisor_email': 'maria@acme.test',
            'supervisor_phone': '+63 (917) 123-4567',
            'required_hours': '486.00',
            'start_date': '2026-01-15',
            'end_date': '2026-05-30',
        }
        data.update(overrides)
        return data

    def test_valid_form_strips_whitespace(self):
        form = PlacementForm(data=self._valid_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['company_name'], 'Acme Tech Solutions')
        self.assertEqual(form.cleaned_data['company_address'], '123 Tech Park')
        self.assertEqual(form.cleaned_data['supervisor_name'], 'Engr. Maria Santos')

    def test_required_hours_bounds(self):
        for bad_hours in ('0', '0.5', '-5', '5000.5', '6000'):
            with self.subTest(hours=bad_hours):
                form = PlacementForm(data=self._valid_data(required_hours=bad_hours))
                self.assertFalse(form.is_valid())
                self.assertIn('required_hours', form.errors)

        for ok_hours in ('1', '486', '5000'):
            with self.subTest(hours=ok_hours):
                form = PlacementForm(data=self._valid_data(required_hours=ok_hours))
                self.assertTrue(form.is_valid(), form.errors)

    def test_end_date_must_be_after_start_date(self):
        for bad_end in ('2026-01-15', '2026-01-10'):
            with self.subTest(end_date=bad_end):
                form = PlacementForm(data=self._valid_data(end_date=bad_end))
                self.assertFalse(form.is_valid())
                self.assertIn('end_date', form.errors)

    def test_supervisor_email_validation(self):
        form = PlacementForm(data=self._valid_data(supervisor_email='not-an-email'))
        self.assertFalse(form.is_valid())
        self.assertIn('supervisor_email', form.errors)

    def test_supervisor_phone_validation(self):
        # Optional empty is allowed
        form_empty = PlacementForm(data=self._valid_data(supervisor_phone='   '))
        self.assertTrue(form_empty.is_valid(), form_empty.errors)
        self.assertEqual(form_empty.cleaned_data['supervisor_phone'], '')

        # Invalid phones
        for bad_phone in ('123456', 'abc-123-4567', '091712345678901234567'):
            with self.subTest(phone=bad_phone):
                form = PlacementForm(data=self._valid_data(supervisor_phone=bad_phone))
                self.assertFalse(form.is_valid())
                self.assertIn('supervisor_phone', form.errors)


class PlacementViewsTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='student_a',
            password='testpassword123',
            first_name='Alice',
            last_name='Reyes',
        )
        self.user_b = User.objects.create_user(
            username='student_b',
            password='testpassword123',
            first_name='Bob',
            last_name='Cruz',
        )
        self.placement_b = OJTPlacement.objects.create(
            user=self.user_b,
            company_name='Globex Corp',
            company_address='456 Makati Ave',
            supervisor_name='Jane Doe',
            supervisor_email='jane@globex.test',
            required_hours=Decimal('400.00'),
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 30),
        )

    def test_dashboard_works_for_user_with_no_placement(self):
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse('home:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Register Your OJT Placement')
        self.assertContains(resp, reverse('placement:save'))

    def test_dashboard_setup_saves_placement_and_redirects_to_home(self):
        self.client.force_login(self.user_a)
        resp = self.client.post(
            reverse('placement:save'),
            {
                'company_name': 'Acme Tech',
                'company_address': '123 Main St',
                'supervisor_name': 'Engr. Santos',
                'supervisor_email': 'santos@acme.test',
                'supervisor_phone': '0917-123-4567',
                'required_hours': '486',
                'start_date': '2026-02-01',
                'end_date': '2026-06-30',
            },
        )
        self.assertRedirects(resp, reverse('home:home'))
        self.assertTrue(OJTPlacement.objects.filter(user=self.user_a, company_name='Acme Tech').exists())

        dash_resp = self.client.get(reverse('home:home'))
        self.assertContains(dash_resp, 'Acme Tech')
        self.assertContains(dash_resp, reverse('placement:placement'))

    def test_other_users_placement_edit_returns_404(self):
        self.client.force_login(self.user_a)
        edit_url = reverse('placement:edit', args=[self.placement_b.pk])

        get_resp = self.client.get(edit_url)
        self.assertEqual(get_resp.status_code, 404)

        post_resp = self.client.post(
            edit_url,
            {
                'company_name': 'Hacked Corp',
                'company_address': '999 Hack St',
                'supervisor_name': 'Hacker',
                'supervisor_email': 'h@hack.test',
                'required_hours': '100',
                'start_date': '2026-01-01',
                'end_date': '2026-06-30',
            },
        )
        self.assertEqual(post_resp.status_code, 404)
        self.placement_b.refresh_from_db()
        self.assertEqual(self.placement_b.company_name, 'Globex Corp')

    def test_shortening_date_range_warns_and_preserves_logs(self):
        placement_a = OJTPlacement.objects.create(
            user=self.user_a,
            company_name='Acme Tech',
            company_address='123 Main St',
            supervisor_name='Engr. Santos',
            supervisor_email='santos@acme.test',
            required_hours=Decimal('486.00'),
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 30),
        )
        log = TimeLog.objects.create(
            placement=placement_a,
            log_date=datetime.date(2026, 6, 15),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal('9.00'),
            status='pending',
        )

        self.client.force_login(self.user_a)
        resp = self.client.post(
            reverse('placement:placement'),
            {
                'company_name': 'Acme Tech',
                'company_address': '123 Main St',
                'supervisor_name': 'Engr. Santos',
                'supervisor_email': 'santos@acme.test',
                'supervisor_phone': '',
                'required_hours': '486.00',
                'start_date': '2026-01-01',
                'end_date': '2026-05-31',
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'fall outside the updated date range')
        self.assertContains(resp, 'No logs were deleted')
        self.assertTrue(TimeLog.objects.filter(pk=log.pk).exists())


class PaceCalculationTableTests(TestCase):
    def test_pace_table_cases(self):
        from apps.placement.pace import compute_pace

        # 2026-11-30 is Monday
        mon = datetime.date(2026, 11, 30)
        fri = datetime.date(2026, 12, 4)
        sat = datetime.date(2026, 12, 5)
        sun = datetime.date(2026, 12, 6)

        cases = [
            # (name, kwargs, expected_status, expected_remaining, expected_percent)
            ('completed_exact', dict(required_hours=100, logged_hours=100, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'completed', Decimal('0.00'), Decimal('100.0')),
            ('over_logged_clamped_100', dict(required_hours=100, logged_hours=125, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'completed', Decimal('0.00'), Decimal('100.0')),
            ('not_started', dict(required_hours=400, logged_hours=0, start_date=datetime.date(2026, 12, 7), end_date=datetime.date(2027, 2, 1), today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=0), 'not_started', Decimal('400.00'), Decimal('0.0')),
            ('ended_incomplete', dict(required_hours=400, logged_hours=200, start_date=datetime.date(2026, 10, 1), end_date=datetime.date(2026, 11, 27), today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=16), 'ended_incomplete', Decimal('200.00'), Decimal('50.0')),
            ('ended_but_completed_is_completed', dict(required_hours=400, logged_hours=400, start_date=datetime.date(2026, 10, 1), end_date=datetime.date(2026, 11, 27), today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=16), 'completed', Decimal('0.00'), Decimal('100.0')),
            ('weekend_only_remaining_impossible', dict(required_hours=100, logged_hours=90, start_date=mon, end_date=sun, today=sat, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'impossible', Decimal('10.00'), Decimal('90.0')),
            ('weekend_working_subset_on_track', dict(required_hours=100, logged_hours=88, start_date=mon, end_date=sun, today=sat, daily_hours=8, working_days='5,6', last_14_days_hours=16), 'on_track', Decimal('12.00'), Decimal('88.0')),
            ('zero_logs_on_track', dict(required_hours=40, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=0), 'on_track', Decimal('40.00'), Decimal('0.0')),
            ('exact_daily_hours_boundary_on_track', dict(required_hours=40, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'on_track', Decimal('40.00'), Decimal('0.0')),
            ('just_above_daily_slightly_behind', dict(required_hours=41, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'slightly_behind', Decimal('41.00'), Decimal('0.0')),
            ('exact_1_25_boundary_is_slightly_behind', dict(required_hours=50, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'slightly_behind', Decimal('50.00'), Decimal('0.0')),
            ('just_above_1_25_boundary_is_behind', dict(required_hours=51, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'behind', Decimal('51.00'), Decimal('0.0')),
            ('exact_12_hours_is_behind_not_impossible', dict(required_hours=60, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'behind', Decimal('60.00'), Decimal('0.0')),
            ('above_12_hours_is_impossible', dict(required_hours=61, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=40), 'impossible', Decimal('61.00'), Decimal('0.0')),
            ('mon_wed_fri_subset_3_days', dict(required_hours=24, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,2,4', last_14_days_hours=0), 'on_track', Decimal('24.00'), Decimal('0.0')),
            ('mon_wed_fri_subset_30_hrs_behind', dict(required_hours=30, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=8, working_days='0,2,4', last_14_days_hours=0), 'slightly_behind', Decimal('30.00'), Decimal('0.0')),
            ('six_day_week_mon_to_sat', dict(required_hours=48, logged_hours=0, start_date=mon, end_date=sat, today=mon, daily_hours=8, working_days='0,1,2,3,4,5', last_14_days_hours=48), 'on_track', Decimal('48.00'), Decimal('0.0')),
            ('custom_6h_daily_target_behind', dict(required_hours=40, logged_hours=0, start_date=mon, end_date=fri, today=mon, daily_hours=6, working_days='0,1,2,3,4', last_14_days_hours=30), 'behind', Decimal('40.00'), Decimal('0.0')),
            ('final_day_8h_left_on_track', dict(required_hours=40, logged_hours=32, start_date=mon, end_date=fri, today=fri, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=32), 'on_track', Decimal('8.00'), Decimal('80.0')),
            ('negative_logged_clamped_0', dict(required_hours=100, logged_hours=-5, start_date=mon, end_date=datetime.date(2026, 12, 18), today=mon, daily_hours=8, working_days='0,1,2,3,4', last_14_days_hours=0), 'on_track', Decimal('100.00'), Decimal('0.0')),
        ]

        for name, kwargs, expected_status, expected_remaining, expected_pct in cases:
            with self.subTest(case=name):
                res = compute_pace(**kwargs)
                self.assertEqual(res['status'], expected_status)
                self.assertEqual(res['remaining_hours'], expected_remaining)
                self.assertEqual(res['percent'], expected_pct)
                self.assertTrue(res['message'])

    def test_projected_finish_date_zero_vs_positive_average(self):
        from apps.placement.pace import compute_pace

        mon = datetime.date(2026, 11, 30)
        end = datetime.date(2026, 12, 18)

        res_zero = compute_pace(100, 20, mon, end, mon, 8, '0,1,2,3,4', 0)
        self.assertIsNone(res_zero['projected_finish_date'])
        self.assertEqual(res_zero['recent_daily_average'], Decimal('0.00'))

        # 14 calendar days ending Mon 2026-11-30 has 10 weekdays (Mon Nov 17..Mon Nov 30).
        # 80 hours / 10 working days = 8.00 hrs/day -> 80 remaining / 8 = 10 working days -> Mon Dec 14.
        res_pos = compute_pace(100, 20, mon, end, mon, 8, '0,1,2,3,4', 80)
        self.assertEqual(res_pos['recent_daily_average'], Decimal('8.00'))
        self.assertEqual(res_pos['projected_finish_date'], datetime.date(2026, 12, 14))

    def test_placement_form_validates_daily_hours_and_working_days(self):
        data = {
            'company_name': 'Acme Tech',
            'company_address': '123 Main St',
            'supervisor_name': 'Engr. Santos',
            'supervisor_email': 'santos@acme.test',
            'supervisor_phone': '',
            'required_hours': '480',
            'daily_hours': '15',
            'working_days': ['0', '1'],
            'start_date': '2026-01-01',
            'end_date': '2026-05-01',
        }
        form_bad = PlacementForm(data=data)
        self.assertFalse(form_bad.is_valid())
        self.assertIn('daily_hours', form_bad.errors)

        data['daily_hours'] = '8'
        form_ok = PlacementForm(data=data)
        self.assertTrue(form_ok.is_valid())
        self.assertEqual(form_ok.cleaned_data['working_days'], '0,1')

    def test_placement_save_and_edit_views(self):
        user = User.objects.create_user(username='pv_user', password='Password123!')
        self.client.force_login(user)

        # Invalid POST to placement:save shows error and redirects
        bad_save = self.client.post(reverse('placement:save'), {'company_name': ''}, follow=True)
        self.assertEqual(bad_save.status_code, 200)

        # Valid POST to placement:save creates placement
        ok_save = self.client.post(
            reverse('placement:save'),
            {
                'company_name': 'Save Corp',
                'company_address': '100 Main St',
                'supervisor_name': 'Engr. Cruz',
                'supervisor_email': 'cruz@save.example',
                'required_hours': '480',
                'start_date': '2026-09-01',
                'end_date': '2026-12-31',
            },
            follow=True,
        )
        self.assertEqual(ok_save.status_code, 200)
        p = OJTPlacement.objects.get(user=user)
        edit_resp = self.client.get(reverse('placement:edit', args=[p.pk]))
        self.assertEqual(edit_resp.status_code, 200)
