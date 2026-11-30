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
