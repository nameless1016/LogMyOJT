import datetime
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.placement.models import OJTPlacement
from apps.reminders.models import Reminder
from apps.time_log.models import ActivityNote, SupervisorVerification, TimeLog
from apps.verification.services import (
    DISCLAIMER_TEXT,
    PORTAL_SESSION_KEY,
    InvalidVerificationError,
    VerificationError,
    cancel_request,
    load_portal_token,
    make_portal_token,
    process_decision,
    request_approval,
)


class VerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.user = User.objects.create_user(
            username='student1',
            password='Password123!',
            first_name='Juan',
            last_name='Dela Cruz',
        )
        self.other_user = User.objects.create_user(
            username='student2',
            password='Password123!',
            first_name='Maria',
            last_name='Clara',
        )
        today = timezone.localdate()
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech Inc.',
            company_address='123 Rizal Ave, Manila',
            supervisor_name='Engr. Pedro Penduko',
            supervisor_email='pedro@acmetech.example',
            required_hours=Decimal('480.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )
        self.other_placement = OJTPlacement.objects.create(
            user=self.other_user,
            company_name='Beta Corp',
            company_address='456 Ayala Ave',
            supervisor_name='Engr. Jose Rizal',
            supervisor_email='jose@betacorp.example',
            required_hours=Decimal('480.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )
        self.log = TimeLog.objects.create(
            placement=self.placement,
            log_date=today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        ActivityNote.objects.create(time_log=self.log, description='Built API endpoints.')

        self.log2 = TimeLog.objects.create(
            placement=self.placement,
            log_date=today - timedelta(days=2),
            time_in=datetime.time(9, 0),
            time_out=datetime.time(18, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        self.other_log = TimeLog.objects.create(
            placement=self.other_placement,
            log_date=today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )

    def test_01_request_approval_creates_43_char_token(self):
        v = request_approval(self.log)
        self.assertEqual(len(v.verification_code), 43)
        self.assertEqual(v.decision, 'pending')
        self.assertFalse(v.is_approved)

    def test_02_tokens_are_unique_across_logs(self):
        v1 = request_approval(self.log)
        v2 = request_approval(self.log2)
        self.assertNotEqual(v1.verification_code, v2.verification_code)

    def test_03_expiry_is_14_days_from_now(self):
        before = timezone.now()
        v = request_approval(self.log)
        after = timezone.now()
        self.assertGreaterEqual(v.expires_at, before + timedelta(days=13, hours=23))
        self.assertLessEqual(v.expires_at, after + timedelta(days=14, seconds=5))

    def test_04_request_approval_sends_one_email_to_supervisor(self):
        request_approval(self.log)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['pedro@acmetech.example'])

    def test_05_email_contains_review_link_and_disclaimer(self):
        v = request_approval(self.log)
        email = mail.outbox[0]
        expected_path = reverse('verification:review', args=[v.verification_code])
        self.assertIn(expected_path, email.body)
        self.assertIn(DISCLAIMER_TEXT, email.body)
        self.assertIn('Built API endpoints.', email.body)

    def test_06_email_subject_strips_newlines_from_student_name(self):
        self.user.first_name = 'Juan\r\nBcc: evil@attacker.example'
        self.user.last_name = 'Cruz\n'
        self.user.save()
        request_approval(self.log)
        subject = mail.outbox[0].subject
        self.assertNotIn('\n', subject)
        self.assertNotIn('\r', subject)

    def test_07_resend_within_24h_is_blocked(self):
        request_approval(self.log)
        with self.assertRaises(VerificationError):
            request_approval(self.log)

    def test_08_resend_after_24h_replaces_token(self):
        v1 = request_approval(self.log)
        old_token = v1.verification_code
        v1.sent_at = timezone.now() - timedelta(hours=25)
        v1.save(update_fields=['sent_at'])

        v2 = request_approval(self.log)
        self.assertNotEqual(v2.verification_code, old_token)
        self.assertEqual(len(mail.outbox), 2)

    def test_09_open_log_without_time_out_cannot_be_requested(self):
        open_log = TimeLog.objects.create(
            placement=self.placement,
            log_date=timezone.localdate(),
            time_in=datetime.time(8, 0),
            time_out=None,
            hours_computed=Decimal('0.00'),
            status='pending',
        )
        with self.assertRaises(VerificationError):
            request_approval(open_log)

    def test_10_approved_log_cannot_be_requested(self):
        self.log.status = 'approved'
        self.log.save(update_fields=['status'])
        with self.assertRaises(VerificationError):
            request_approval(self.log)

    def test_11_student_cannot_request_for_another_users_log_404(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('verification:request', args=[self.other_log.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_12_get_review_shows_details_and_never_mutates(self):
        v = request_approval(self.log)
        url = reverse('verification:review', args=[v.verification_code])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Acme Tech Inc.')
        self.assertContains(resp, 'Built API endpoints.')
        self.log.refresh_from_db()
        v.refresh_from_db()
        self.assertEqual(self.log.status, 'pending')
        self.assertEqual(v.decision, 'pending')
        self.assertFalse(v.is_approved)

    def test_13_tampered_token_shows_neutral_invalid_page(self):
        resp = self.client.get(reverse('verification:review', args=['tampered-invalid-token']))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'This link is not valid or has expired.')
        self.assertNotContains(resp, 'Acme Tech Inc.')

    def test_14_expired_token_shows_same_neutral_invalid_page(self):
        v = request_approval(self.log)
        v.expires_at = timezone.now() - timedelta(minutes=1)
        v.save(update_fields=['expires_at'])
        resp = self.client.get(reverse('verification:review', args=[v.verification_code]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'This link is not valid or has expired.')
        self.assertNotContains(resp, 'Acme Tech Inc.')

    def test_15_post_approve_updates_log_and_verification(self):
        v = request_approval(self.log)
        url = reverse('verification:decide', args=[v.verification_code])
        resp = self.client.post(url, {'decision': 'approved', 'remarks': 'Good work'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Thank you')

        self.log.refresh_from_db()
        v.refresh_from_db()
        self.assertEqual(self.log.status, 'approved')
        self.assertEqual(v.decision, 'approved')
        self.assertTrue(v.is_approved)
        self.assertIsNotNone(v.decided_at)
        self.assertIsNotNone(v.approved_at)

    def test_16_post_reject_without_remarks_fails_validation(self):
        v = request_approval(self.log)
        url = reverse('verification:decide', args=[v.verification_code])
        resp = self.client.post(url, {'decision': 'rejected', 'remarks': ''})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'at least 5 characters')
        self.log.refresh_from_db()
        self.assertEqual(self.log.status, 'pending')

    def test_17_post_reject_with_short_remarks_fails_validation(self):
        v = request_approval(self.log)
        url = reverse('verification:decide', args=[v.verification_code])
        resp = self.client.post(url, {'decision': 'rejected', 'remarks': 'no'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'at least 5 characters')
        self.log.refresh_from_db()
        self.assertEqual(self.log.status, 'pending')

    def test_18_post_reject_with_valid_remarks_updates_log(self):
        v = request_approval(self.log)
        url = reverse('verification:decide', args=[v.verification_code])
        resp = self.client.post(url, {'decision': 'rejected', 'remarks': 'Wrong time out recorded.'})
        self.assertEqual(resp.status_code, 200)
        self.log.refresh_from_db()
        v.refresh_from_db()
        self.assertEqual(self.log.status, 'rejected')
        self.assertEqual(v.decision, 'rejected')
        self.assertFalse(v.is_approved)
        self.assertEqual(v.remarks, 'Wrong time out recorded.')

    def test_19_single_decision_only_second_post_rejected(self):
        v = request_approval(self.log)
        process_decision(v.verification_code, 'approved', 'Looks good')
        with self.assertRaises(InvalidVerificationError):
            process_decision(v.verification_code, 'rejected', 'Changed my mind')

        resp = self.client.post(
            reverse('verification:decide', args=[v.verification_code]),
            {'decision': 'rejected', 'remarks': 'Changed my mind'},
        )
        self.assertContains(resp, 'This link is not valid or has expired.')

    def test_20_approved_log_becomes_locked_for_editing_and_deleting(self):
        v = request_approval(self.log)
        self.client.post(reverse('verification:decide', args=[v.verification_code]), {'decision': 'approved'})

        self.client.force_login(self.user)
        edit_resp = self.client.get(reverse('time_log:edit', args=[self.log.pk]))
        self.assertEqual(edit_resp.status_code, 302)
        del_resp = self.client.post(reverse('time_log:delete', args=[self.log.pk]))
        self.assertEqual(del_resp.status_code, 302)
        self.assertTrue(TimeLog.objects.filter(pk=self.log.pk).exists())

    def test_21_decision_creates_reminder_for_student(self):
        v = request_approval(self.log)
        process_decision(v.verification_code, 'approved')
        reminder = Reminder.objects.filter(user=self.user, reminder_type='approval_update').first()
        self.assertIsNotNone(reminder)
        self.assertIn('approved', reminder.message)
        self.assertIn('Engr. Pedro Penduko', reminder.message)

    def test_22_rate_limit_returns_429_after_20_requests(self):
        v = request_approval(self.log)
        url = reverse('verification:review', args=[v.verification_code])
        for _ in range(20):
            resp = self.client.get(url, REMOTE_ADDR='192.0.2.55')
            self.assertEqual(resp.status_code, 200)
        blocked = self.client.get(url, REMOTE_ADDR='192.0.2.55')
        self.assertEqual(blocked.status_code, 429)

    def test_23_cancel_request_removes_pending_verification(self):
        v = request_approval(self.log)
        token = v.verification_code
        cancel_request(self.log)
        self.assertFalse(SupervisorVerification.objects.filter(time_log=self.log).exists())
        resp = self.client.get(reverse('verification:review', args=[token]))
        self.assertContains(resp, 'This link is not valid or has expired.')

    def test_24_bulk_view_sends_one_email_for_selected_logs(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('verification:bulk'),
            {'log_ids': [self.log.pk, self.log2.pk]},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        v1 = SupervisorVerification.objects.get(time_log=self.log)
        v2 = SupervisorVerification.objects.get(time_log=self.log2)
        self.assertIn(reverse('verification:review', args=[v1.verification_code]), mail.outbox[0].body)
        self.assertIn(reverse('verification:review', args=[v2.verification_code]), mail.outbox[0].body)

    def test_25_cancel_view_returns_404_for_other_users_log(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('verification:cancel', args=[self.other_log.pk]))
        self.assertEqual(resp.status_code, 404)


class SupervisorPortalTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        today = timezone.localdate()

        self.student_a = User.objects.create_user(
            username='intern_a',
            password='Password123!',
            first_name='Ana',
            last_name='Santos',
        )
        self.student_b = User.objects.create_user(
            username='intern_b',
            password='Password123!',
            first_name='Ben',
            last_name='Reyes',
        )
        self.student_other = User.objects.create_user(
            username='intern_c',
            password='Password123!',
            first_name='Carla',
            last_name='Lim',
        )

        self.placement_a = OJTPlacement.objects.create(
            user=self.student_a,
            company_name='Acme Tech Inc.',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro Penduko',
            supervisor_email='pedro@acmetech.example',
            required_hours=Decimal('480.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )
        # Same supervisor email with different casing
        self.placement_b = OJTPlacement.objects.create(
            user=self.student_b,
            company_name='Acme Tech Inc.',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro Penduko',
            supervisor_email='PEDRO@AcmeTech.example',
            required_hours=Decimal('480.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )
        # Different supervisor
        self.placement_other = OJTPlacement.objects.create(
            user=self.student_other,
            company_name='Beta Corp',
            company_address='456 Ayala Ave',
            supervisor_name='Engr. Jose Rizal',
            supervisor_email='jose@betacorp.example',
            required_hours=Decimal('480.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )

        self.log_a1 = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        self.log_b1 = TimeLog.objects.create(
            placement=self.placement_b,
            log_date=today - timedelta(days=1),
            time_in=datetime.time(9, 0),
            time_out=datetime.time(18, 0),
            break_minutes=60,
            hours_computed=Decimal('8.00'),
            status='pending',
        )
        self.log_other = TimeLog.objects.create(
            placement=self.placement_other,
            log_date=today - timedelta(days=1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(16, 0),
            break_minutes=60,
            hours_computed=Decimal('7.00'),
            status='pending',
        )

        self.v_a1 = request_approval(self.log_a1)
        self.v_b1 = request_approval(self.log_b1)
        self.v_other = request_approval(self.log_other)

    def _access_portal(self, email='pedro@acmetech.example'):
        token = make_portal_token(email)
        return self.client.get(reverse('verification:portal_access', args=[token]))

    def test_01_email_contains_portal_access_link(self):
        self.assertIn('/supervisor/access/', mail.outbox[0].body)
        self.assertIn('See all pending entries for you', mail.outbox[0].body)

    def test_02_signed_token_valid_sets_session_and_redirects(self):
        resp = self._access_portal('pedro@acmetech.example')
        self.assertRedirects(resp, reverse('verification:portal'))
        self.assertEqual(self.client.session.get(PORTAL_SESSION_KEY), 'pedro@acmetech.example')
        self.assertEqual(self.client.session.get_expiry_age(), 12 * 3600)

    def test_03_signed_token_expired_shows_invalid_page(self):
        token = make_portal_token('pedro@acmetech.example')
        self.assertIsNone(load_portal_token(token, max_age=-1))
        from unittest.mock import patch
        with patch('apps.verification.views.load_portal_token', return_value=None):
            resp = self.client.get(reverse('verification:portal_access', args=[token]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'This link is not valid or has expired.')
        self.assertIsNone(self.client.session.get(PORTAL_SESSION_KEY))

    def test_04_signed_token_tampered_shows_invalid_page(self):
        token = make_portal_token('pedro@acmetech.example') + 'tamper'
        resp = self.client.get(reverse('verification:portal_access', args=[token]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'This link is not valid or has expired.')

    def test_05_portal_without_session_is_blocked(self):
        resp = self.client.get(reverse('verification:portal'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'This link is not valid or has expired.')
        self.assertNotContains(resp, 'Ana Santos')

    def test_06_portal_sets_cache_control_no_store(self):
        self._access_portal()
        resp = self.client.get(reverse('verification:portal'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('no-store', resp.headers.get('Cache-Control', ''))

    def test_07_case_insensitive_email_shows_both_students_only(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.get(reverse('verification:portal'))
        self.assertContains(resp, 'Ana Santos')
        self.assertContains(resp, 'Ben Reyes')
        self.assertNotContains(resp, 'Carla Lim')

    def test_08_supervisor_a_cannot_decide_supervisor_b_entry_by_id(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.post(
            reverse('verification:portal_decide'),
            {'action': 'approved', 'verification_ids': [self.v_other.pk]},
        )
        self.assertEqual(resp.status_code, 200)
        self.v_other.refresh_from_db()
        self.log_other.refresh_from_db()
        self.assertEqual(self.v_other.decision, 'pending')
        self.assertEqual(self.log_other.status, 'pending')

    def test_09_bulk_approve_updates_both_students_logs_and_creates_reminders(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.post(
            reverse('verification:portal_decide'),
            {'action': 'approved', 'verification_ids': [self.v_a1.pk, self.v_b1.pk]},
        )
        self.assertRedirects(resp, reverse('verification:portal'))
        self.log_a1.refresh_from_db()
        self.log_b1.refresh_from_db()
        self.assertEqual(self.log_a1.status, 'approved')
        self.assertEqual(self.log_b1.status, 'approved')
        self.assertTrue(Reminder.objects.filter(user=self.student_a).exists())
        self.assertTrue(Reminder.objects.filter(user=self.student_b).exists())

    def test_10_bulk_reject_requires_remarks(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.post(
            reverse('verification:portal_decide'),
            {'action': 'rejected', 'verification_ids': [self.v_a1.pk], 'remarks': 'no'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'at least 5 characters')
        self.log_a1.refresh_from_db()
        self.assertEqual(self.log_a1.status, 'pending')

    def test_11_bulk_reject_with_valid_remarks_updates_logs(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.post(
            reverse('verification:portal_decide'),
            {
                'action': 'rejected',
                'verification_ids': [self.v_a1.pk, self.v_b1.pk],
                'remarks': 'Please clarify afternoon tasks.',
            },
        )
        self.assertRedirects(resp, reverse('verification:portal'))
        self.log_a1.refresh_from_db()
        self.log_b1.refresh_from_db()
        self.assertEqual(self.log_a1.status, 'rejected')
        self.assertEqual(self.log_b1.status, 'rejected')

    def test_12_approve_all_student_button_approves_only_that_student(self):
        self._access_portal('pedro@acmetech.example')
        resp = self.client.post(
            reverse('verification:portal_decide'),
            {'action': 'approve_all_student', 'student_id': self.student_a.pk},
        )
        self.assertRedirects(resp, reverse('verification:portal'))
        self.log_a1.refresh_from_db()
        self.log_b1.refresh_from_db()
        self.assertEqual(self.log_a1.status, 'approved')
        self.assertEqual(self.log_b1.status, 'pending')

    def test_13_history_shows_only_decided_entries_and_filters(self):
        process_decision(self.v_a1.verification_code, 'approved')
        self._access_portal('pedro@acmetech.example')

        resp = self.client.get(reverse('verification:portal_history'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('no-store', resp.headers.get('Cache-Control', ''))
        self.assertContains(resp, 'Ana Santos')
        self.assertNotContains(resp, 'Ben Reyes')

        resp_rej = self.client.get(reverse('verification:portal_history') + '?decision=rejected')
        self.assertEqual(len(resp_rej.context['entries']), 0)
        self.assertContains(resp_rej, 'No decided entries in the last 60 days.')

    def test_14_logout_clears_session_key(self):
        self._access_portal('pedro@acmetech.example')
        self.assertEqual(self.client.session.get(PORTAL_SESSION_KEY), 'pedro@acmetech.example')
        resp = self.client.post(reverse('verification:portal_logout'))
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(self.client.session.get(PORTAL_SESSION_KEY))

        after = self.client.get(reverse('verification:portal'))
        self.assertContains(after, 'This link is not valid or has expired.')

    def test_15_empty_state_shown_when_no_pending_entries(self):
        process_decision(self.v_a1.verification_code, 'approved')
        process_decision(self.v_b1.verification_code, 'approved')
        self.client.force_login(self.student_a)
        # Student request/resend/cancel/bulk paths for coverage
        req_resp = self.client.post(reverse('verification:request', args=[self.log_a1.pk]), follow=True)
        self.assertEqual(req_resp.status_code, 200)
        resend_resp = self.client.post(reverse('verification:resend', args=[self.log_a1.pk]), follow=True)
        self.assertEqual(resend_resp.status_code, 200)
        cancel_resp = self.client.post(reverse('verification:cancel', args=[self.log_a1.pk]), follow=True)
        self.assertEqual(cancel_resp.status_code, 200)
        bulk_empty = self.client.post(reverse('verification:bulk'), {}, follow=True)
        self.assertContains(bulk_empty, 'select at least one')

        # Invalid token POST on decide_view
        invalid_decide = self.client.post(
            reverse('verification:decide', args=['missing-token']),
            {'decision': 'approved'},
        )
        self.assertContains(invalid_decide, 'This link is not valid or has expired.')

        self._access_portal('pedro@acmetech.example')
        resp = self.client.get(reverse('verification:portal'))
        self.assertContains(resp, 'Nothing waiting for you. Thank you!')

