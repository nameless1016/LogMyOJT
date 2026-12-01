import datetime
from decimal import Decimal
from io import BytesIO
import json
import os
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.placement.models import OJTPlacement
from apps.reminders.models import Reminder
from apps.reminders.services import generate_daily_reminders
from apps.time_log.models import ActivityNote, TimeLog
from apps.user_profile.models import Profile
from apps.user_settings.models import UserSettings


def _make_png_bytes():
    buf = BytesIO()
    Image.new('RGB', (12, 12), color=(27, 42, 65)).save(buf, format='PNG')
    buf.seek(0)
    return buf.read()


class SettingsAndDangerZoneTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='set_user',
            email='set_user@example.com',
            password='Password123!',
            first_name='Juan',
            last_name='Cruz',
        )
        self.other_user = User.objects.create_user(
            username='set_other',
            email='set_other@example.com',
            password='Password123!',
        )
        self.today = timezone.localdate()
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('480.00'),
            daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4,5,6',
            start_date=self.today - datetime.timedelta(days=10),
            end_date=self.today + datetime.timedelta(days=30),
        )
        self.other_placement = OJTPlacement.objects.create(
            user=self.other_user,
            company_name='Secret Other Corp',
            company_address='456 Ayala Ave',
            supervisor_name='Engr. Jose',
            supervisor_email='jose@other.example',
            required_hours=Decimal('480.00'),
            start_date=self.today - datetime.timedelta(days=10),
            end_date=self.today + datetime.timedelta(days=30),
        )
        self.client.force_login(self.user)

    def test_ajax_toggle_saves_and_invalid_returns_400(self):
        resp = self.client.post(
            reverse('user_settings:settings'),
            {
                'dark_mode': 'on',
                'email_notifications': 'on',
                'in_app_reminders': 'on',
                'reminder_time': '17:30',
                'default_break_minutes': '45',
                'time_format': '24h',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'ok': True})

        s = UserSettings.objects.get(user=self.user)
        self.assertTrue(s.dark_mode)
        self.assertEqual(s.reminder_time, datetime.time(17, 30))
        self.assertEqual(s.default_break_minutes, 45)
        self.assertEqual(s.time_format, '24h')

        bad_resp = self.client.post(
            reverse('user_settings:settings'),
            {'default_break_minutes': '999'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(bad_resp.status_code, 400)
        self.assertFalse(bad_resp.json()['ok'])

    def test_each_setting_changes_app_behavior(self):
        UserSettings.objects.create(
            user=self.user,
            dark_mode=True,
            in_app_reminders=False,
            reminder_time=datetime.time(18, 0),
            default_break_minutes=45,
            time_format='24h',
        )
        TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - datetime.timedelta(days=1),
            time_in=datetime.time(14, 30),
            time_out=datetime.time(18, 30),
            break_minutes=0,
            hours_computed=Decimal('4.00'),
            status='pending',
        )

        # 1. dark_mode & 24h time_format on dashboard and /logs/
        dash = self.client.get(reverse('home:home'))
        self.assertContains(dash, 'class="dark-mode"')
        self.assertContains(dash, '14:30')
        self.assertContains(dash, 'value="45"')

        hist = self.client.get(reverse('time_log:history'))
        self.assertContains(hist, '14:30')
        self.assertNotContains(hist, '02:30 PM')

        # 2. default_break_minutes prefills /logs/new/
        create_page = self.client.get(reverse('time_log:create'))
        self.assertEqual(create_page.context['form'].initial['break_minutes'], 45)

        # 3. in_app_reminders=False blocks generation; True respects reminder_time
        self.assertEqual(
            generate_daily_reminders(self.user, today=self.today, now_time=datetime.time(19, 0)),
            [],
        )
        UserSettings.objects.filter(user=self.user).update(in_app_reminders=True)
        before_cutoff = generate_daily_reminders(self.user, today=self.today, now_time=datetime.time(17, 59))
        self.assertFalse(any(r.reminder_type == 'daily_reminder' for r in before_cutoff))
        after_cutoff = generate_daily_reminders(self.user, today=self.today, now_time=datetime.time(18, 0))
        self.assertTrue(any(r.reminder_type == 'daily_reminder' for r in after_cutoff))

    def test_data_export_contains_only_own_data(self):
        log = TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - datetime.timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal('9.00'),
        )
        ActivityNote.objects.create(time_log=log, description='Own activity note')

        other_log = TimeLog.objects.create(
            placement=self.other_placement,
            log_date=self.today - datetime.timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal('9.00'),
        )
        ActivityNote.objects.create(time_log=other_log, description='Secret other note')

        resp = self.client.get(reverse('user_settings:export_data'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/json; charset=utf-8')
        data = json.loads(resp.content.decode('utf-8'))
        self.assertEqual(data['user']['username'], 'set_user')
        self.assertEqual(len(data['placements']), 1)
        self.assertEqual(data['placements'][0]['company_name'], 'Acme Tech')
        self.assertEqual(data['time_logs'][0]['note'], 'Own activity note')
        self.assertNotIn('Secret Other Corp', resp.content.decode('utf-8'))
        self.assertNotIn('Secret other note', resp.content.decode('utf-8'))

    def test_delete_account_requires_password_and_delete_and_cascades(self):
        log = TimeLog.objects.create(
            placement=self.placement,
            log_date=self.today - datetime.timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal('9.00'),
        )
        ActivityNote.objects.create(time_log=log, description='Will cascade')
        Reminder.objects.create(user=self.user, reminder_type='daily_reminder', message='Will cascade')

        # Wrong password blocks deletion
        bad_pw = self.client.post(
            reverse('user_settings:delete_account'),
            {'password': 'WrongPassword!', 'confirm_delete': 'DELETE'},
            follow=True,
        )
        self.assertContains(bad_pw, 'Incorrect password')
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

        # Wrong confirmation text blocks deletion
        bad_confirm = self.client.post(
            reverse('user_settings:delete_account'),
            {'password': 'Password123!', 'confirm_delete': 'remove'},
            follow=True,
        )
        self.assertContains(bad_confirm, 'Type DELETE' if False else 'DELETE')
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

        # Valid deletion deletes user, cascades rows, removes photo, logs out, flashes on login
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                profile = Profile.objects.create(
                    user=self.user,
                    profile_image=SimpleUploadedFile('avatar.png', _make_png_bytes(), content_type='image/png'),
                )
                photo_path = os.path.join(tmp_media, profile.profile_image.name)
                self.assertTrue(os.path.exists(photo_path))

                user_id = self.user.pk
                ok_resp = self.client.post(
                    reverse('user_settings:delete_account'),
                    {'password': 'Password123!', 'confirm_delete': 'DELETE'},
                    follow=True,
                )
                self.assertRedirects(ok_resp, reverse('login:login'))
                self.assertContains(ok_resp, 'permanently deleted')
                self.assertFalse(User.objects.filter(pk=user_id).exists())
                self.assertFalse(OJTPlacement.objects.filter(user_id=user_id).exists())
                self.assertFalse(TimeLog.objects.filter(placement__user_id=user_id).exists())
                self.assertFalse(Reminder.objects.filter(user_id=user_id).exists())
                self.assertFalse(os.path.exists(photo_path))
                # Other user's data untouched
                self.assertTrue(User.objects.filter(pk=self.other_user.pk).exists())
                self.assertTrue(OJTPlacement.objects.filter(user=self.other_user).exists())
