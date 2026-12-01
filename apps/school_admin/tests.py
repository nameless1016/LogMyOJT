from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse

from apps.register.forms import RegistrationForm
from apps.school_admin.models import INVITE_ALPHABET, Section
from apps.school_admin.permissions import is_coordinator
from apps.school_admin.selectors import students_visible_to
from apps.user_profile.forms import ProfileForm
from apps.user_profile.models import Profile


class SchoolAdminFoundationTests(TestCase):
    def setUp(self):
        self.coord = User.objects.create_user(
            username='coord1',
            email='coord1@school.edu',
            password='Password123!',
            first_name='Prof',
            last_name='Garcia',
        )
        Profile.objects.create(user=self.coord, role='coordinator')

        self.other_coord = User.objects.create_user(
            username='coord2',
            email='coord2@school.edu',
            password='Password123!',
        )
        Profile.objects.create(user=self.other_coord, role='coordinator')

        self.student = User.objects.create_user(
            username='stud1',
            email='stud1@school.edu',
            password='Password123!',
            first_name='Ana',
            last_name='Cruz',
        )
        self.student_profile = Profile.objects.create(user=self.student, role='student')

    def test_01_coordinator_redirects_to_school_dashboard_after_login(self):
        resp = self.client.post(
            reverse('login:login'),
            {'username': 'coord1', 'password': 'Password123!'},
        )
        self.assertRedirects(resp, reverse('school_admin:dashboard'))

    def test_02_student_redirects_to_home_after_login(self):
        resp = self.client.post(
            reverse('login:login'),
            {'username': 'stud1', 'password': 'Password123!'},
        )
        self.assertRedirects(resp, reverse('home:home'))

    def test_03_student_cannot_open_school_urls_404(self):
        self.client.force_login(self.student)
        for name in ('school_admin:dashboard', 'school_admin:students', 'school_admin:sections'):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 404)

    def test_04_anonymous_redirects_to_login_on_school(self):
        resp = self.client.get(reverse('school_admin:dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login:login'), resp['Location'])

    def test_05_coordinator_redirected_from_student_only_pages(self):
        self.client.force_login(self.coord)
        for url in ('/', '/logs/', '/placement/', '/summary/', '/reports/'):
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertRedirects(resp, reverse('school_admin:dashboard'))

    def test_06_school_dashboard_renders_school_topbar_and_tabs(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'School view')
        self.assertContains(resp, '>Overview<')
        self.assertContains(resp, '>Students<')
        self.assertContains(resp, '>Sections<')

    def test_07_students_visible_to_includes_consenting_in_own_section(self):
        sec = Section.objects.create(name='BSCS 4A', term='OJT 2026', coordinator=self.coord)
        self.student_profile.section = sec
        self.student_profile.share_with_school = True
        self.student_profile.save()

        visible = list(students_visible_to(self.coord))
        self.assertEqual(visible, [self.student_profile])

    def test_08_students_visible_to_excludes_non_consenting_and_sectionless(self):
        sec = Section.objects.create(name='BSCS 4A', term='OJT 2026', coordinator=self.coord)
        self.student_profile.section = sec
        self.student_profile.share_with_school = False
        self.student_profile.save()
        self.assertEqual(list(students_visible_to(self.coord)), [])

        # Consent on, then leave section -> disappears immediately
        self.student_profile.share_with_school = True
        self.student_profile.section = None
        self.student_profile.save()
        self.assertEqual(list(students_visible_to(self.coord)), [])

    def test_09_students_visible_to_excludes_other_coordinator_students(self):
        other_sec = Section.objects.create(name='BSIT 4B', term='OJT 2026', coordinator=self.other_coord)
        self.student_profile.section = other_sec
        self.student_profile.share_with_school = True
        self.student_profile.save()

        self.assertEqual(list(students_visible_to(self.coord)), [])
        self.assertEqual(list(students_visible_to(self.other_coord)), [self.student_profile])

    def test_10_make_coordinator_promote_and_revoke(self):
        out1 = StringIO()
        call_command('make_coordinator', 'stud1', stdout=out1)
        self.assertIn("Promoted 'stud1' to coordinator.", out1.getvalue())
        self.student.refresh_from_db()
        self.assertTrue(is_coordinator(self.student))

        out2 = StringIO()
        call_command('make_coordinator', 'stud1', '--revoke', stdout=out2)
        self.assertIn("Revoked coordinator role for 'stud1'", out2.getvalue())
        self.student.refresh_from_db()
        self.assertFalse(is_coordinator(self.student))

        with self.assertRaises(CommandError):
            call_command('make_coordinator', 'does_not_exist')

    def test_11_invite_codes_unique_and_allowed_alphabet(self):
        codes = set()
        for i in range(15):
            sec = Section.objects.create(name=f'Sec {i}', term='OJT 2026', coordinator=self.coord)
            self.assertEqual(len(sec.invite_code), 8)
            self.assertTrue(all(ch in INVITE_ALPHABET for ch in sec.invite_code))
            for forbidden in ('O', '0', 'I', '1'):
                self.assertNotIn(forbidden, sec.invite_code)
            codes.add(sec.invite_code)
        self.assertEqual(len(codes), 15)

    def test_12_forms_do_not_expose_role_and_ignore_posted_role(self):
        self.assertNotIn('role', ProfileForm().fields)
        self.assertNotIn('role', RegistrationForm().fields)

        self.client.force_login(self.student)
        self.client.post(
            reverse('profile:profile'),
            {
                'first_name': 'Ana',
                'last_name': 'Cruz',
                'email': 'stud1@school.edu',
                'role': 'coordinator',
            },
        )
        self.student_profile.refresh_from_db()
        self.assertEqual(self.student_profile.role, 'student')

        self.client.logout()
        self.client.post(
            reverse('register:register'),
            {
                'first_name': 'Hacker',
                'last_name': 'User',
                'username': 'hacker1',
                'email': 'hacker1@school.edu',
                'password': 'Password123!',
                'password_confirm': 'Password123!',
                'role': 'coordinator',
            },
        )
        hacker = User.objects.get(username='hacker1')
        self.assertFalse(is_coordinator(hacker))


class StudentSectionJoinTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

        self.coord = User.objects.create_user(
            username='s_coord',
            password='Password123!',
            first_name='Prof',
            last_name='Reyes',
        )
        Profile.objects.create(user=self.coord, role='coordinator')
        self.section = Section.objects.create(name='BSIT 4A', term='OJT 2026', coordinator=self.coord)
        self.inactive_section = Section.objects.create(
            name='Old Sec',
            term='OJT 2025',
            coordinator=self.coord,
            is_active=False,
        )

        self.student = User.objects.create_user(username='s_stud', password='Password123!')
        self.profile = Profile.objects.create(user=self.student, role='student')

    def test_join_requires_explicit_consent(self):
        self.client.force_login(self.student)
        resp = self.client.post(
            reverse('school_admin:join'),
            {'invite_code': self.section.invite_code.lower()},
            follow=True,
        )
        self.assertContains(resp, 'must agree to share')
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.section)
        self.assertFalse(self.profile.share_with_school)

    def test_valid_code_case_insensitive_with_spaces_joins(self):
        self.client.force_login(self.student)
        resp = self.client.post(
            reverse('school_admin:join'),
            {'invite_code': f"  {self.section.invite_code.lower()}  ", 'consent': 'on'},
            follow=True,
        )
        self.assertContains(resp, 'BSIT 4A')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.section, self.section)
        self.assertTrue(self.profile.share_with_school)
        self.assertEqual(list(students_visible_to(self.coord)), [self.profile])

    def test_wrong_or_inactive_code_returns_generic_invalid_code(self):
        self.client.force_login(self.student)
        for bad_code in ('WRONGCODE', self.inactive_section.invite_code):
            resp = self.client.post(
                reverse('school_admin:join'),
                {'invite_code': bad_code, 'consent': 'on'},
                follow=True,
            )
            self.assertContains(resp, 'Invalid code')
            self.profile.refresh_from_db()
            self.assertIsNone(self.profile.section)

    def test_toggle_sharing_off_and_on_updates_coordinator_visibility(self):
        self.profile.section = self.section
        self.profile.share_with_school = True
        self.profile.save()
        self.assertEqual(list(students_visible_to(self.coord)), [self.profile])

        self.client.force_login(self.student)
        self.client.post(reverse('school_admin:sharing'), {}, follow=True)
        self.assertEqual(list(students_visible_to(self.coord)), [])

        self.client.post(reverse('school_admin:sharing'), {'share_with_school': 'on'}, follow=True)
        self.assertEqual(list(students_visible_to(self.coord)), [self.profile])

    def test_leave_section_clears_section_and_consent(self):
        self.profile.section = self.section
        self.profile.share_with_school = True
        self.profile.save()

        self.client.force_login(self.student)
        resp = self.client.post(reverse('school_admin:leave'), follow=True)
        self.assertContains(resp, 'left the section')
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.section)
        self.assertFalse(self.profile.share_with_school)
        self.assertEqual(list(students_visible_to(self.coord)), [])

    def test_join_rate_limit_blocks_after_10_attempts(self):
        self.client.force_login(self.student)
        for _ in range(10):
            resp = self.client.post(
                reverse('school_admin:join'),
                {'invite_code': 'BADCODE', 'consent': 'on'},
                follow=True,
            )
            self.assertContains(resp, 'Invalid code')

        blocked = self.client.post(
            reverse('school_admin:join'),
            {'invite_code': self.section.invite_code, 'consent': 'on'},
            follow=True,
        )
        self.assertContains(blocked, 'Too many join attempts')
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.section)

    def test_coordinator_cannot_join_section_as_student(self):
        self.client.force_login(self.coord)
        resp = self.client.post(
            reverse('school_admin:join'),
            {'invite_code': self.section.invite_code, 'consent': 'on'},
        )
        self.assertRedirects(resp, reverse('school_admin:dashboard'))
        coord_profile = Profile.objects.get(user=self.coord)
        self.assertIsNone(coord_profile.section)


class CoordinatorDashboardAndSectionsTests(TestCase):
    def setUp(self):
        import datetime
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from apps.placement.models import OJTPlacement
        from apps.time_log.models import SupervisorVerification, TimeLog

        self.today = timezone.localdate()
        self.coord = User.objects.create_user(username='c_main', password='Password123!')
        Profile.objects.create(user=self.coord, role='coordinator')

        self.other_coord = User.objects.create_user(username='c_other', password='Password123!')
        Profile.objects.create(user=self.other_coord, role='coordinator')

        self.sec1 = Section.objects.create(name='BSCS 4A', term='OJT 2026', coordinator=self.coord)
        self.sec2 = Section.objects.create(name='BSCS 4B', term='OJT 2026', coordinator=self.coord)
        self.other_sec = Section.objects.create(name='Other Sec', term='OJT 2026', coordinator=self.other_coord)

        # Student 1: completed (100/100 approved)
        self.u1 = User.objects.create_user(username='st1', email='st1@secret.edu', password='Password123!', first_name='Ana', last_name='Alpha')
        self.p1 = Profile.objects.create(user=self.u1, student_id='2023-001', course='BSCS', section=self.sec1, share_with_school=True)
        pl1 = OJTPlacement.objects.create(
            user=self.u1, company_name='Acme Corp', company_address='1 Main', supervisor_name='Sup A',
            supervisor_email='supa@acme.test', required_hours=Decimal('10.00'), daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4,5,6', start_date=self.today - timedelta(days=5), end_date=self.today + timedelta(days=20),
        )
        TimeLog.objects.create(
            placement=pl1, log_date=self.today - timedelta(days=1), time_in=datetime.time(8, 0),
            time_out=datetime.time(18, 0), hours_computed=Decimal('10.00'), status='approved',
        )

        # Student 2: behind & inactive (>7 days since last log), plus 1 pending verification
        self.u2 = User.objects.create_user(username='st2', email='st2@secret.edu', password='Password123!', first_name='Ben', last_name='Beta')
        self.p2 = Profile.objects.create(user=self.u2, student_id='2023-002', course='BSIT', section=self.sec2, share_with_school=True)
        pl2 = OJTPlacement.objects.create(
            user=self.u2, company_name='=EVIL_CO', company_address='2 Main', supervisor_name='Sup B',
            supervisor_email='supb@beta.test', required_hours=Decimal('100.00'), daily_hours=Decimal('8.00'),
            working_days='0,1,2,3,4,5,6', start_date=self.today - timedelta(days=20), end_date=self.today + timedelta(days=4),
        )
        log2 = TimeLog.objects.create(
            placement=pl2, log_date=self.today - timedelta(days=10), time_in=datetime.time(8, 0),
            time_out=datetime.time(16, 0), hours_computed=Decimal('8.00'), status='pending',
        )
        SupervisorVerification.objects.create(
            time_log=log2, verification_code='tok-a2-pending', decision='pending',
        )

        # Student 3: non-consenting in sec1 (must NEVER appear)
        self.u3 = User.objects.create_user(username='st3', email='st3@secret.edu', password='Password123!', first_name='Hidden', last_name='Student')
        self.p3 = Profile.objects.create(user=self.u3, student_id='2023-003', section=self.sec1, share_with_school=False)

        # Student 4: consenting in other_coord's section (must NEVER appear for self.coord)
        self.u4 = User.objects.create_user(username='st4', email='st4@secret.edu', password='Password123!', first_name='Other', last_name='CoordStud')
        self.p4 = Profile.objects.create(user=self.u4, student_id='2023-004', section=self.other_sec, share_with_school=True)

    def test_01_all_views_blocked_for_student_404(self):
        self.client.force_login(self.u1)
        get_urls = [
            reverse('school_admin:dashboard'),
            reverse('school_admin:students'),
            reverse('school_admin:students_export'),
            reverse('school_admin:sections'),
            reverse('school_admin:section_detail', args=[self.sec1.pk]),
        ]
        for url in get_urls:
            self.assertEqual(self.client.get(url).status_code, 404)
        for url in [
            reverse('school_admin:section_regenerate', args=[self.sec1.pk]),
            reverse('school_admin:section_toggle', args=[self.sec1.pk]),
        ]:
            self.assertEqual(self.client.post(url).status_code, 404)

    def test_02_all_views_redirect_anonymous_to_login(self):
        for url in [
            reverse('school_admin:dashboard'),
            reverse('school_admin:students'),
            reverse('school_admin:students_export'),
            reverse('school_admin:sections'),
            reverse('school_admin:section_detail', args=[self.sec1.pk]),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse('login:login'), resp['Location'])

    def test_03_other_coordinator_section_returns_404(self):
        self.client.force_login(self.coord)
        self.assertEqual(self.client.get(reverse('school_admin:section_detail', args=[self.other_sec.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('school_admin:section_regenerate', args=[self.other_sec.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('school_admin:section_toggle', args=[self.other_sec.pk])).status_code, 404)

    def test_04_roster_shows_only_consenting_own_students_and_no_emails(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:students'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Ana Alpha')
        self.assertContains(resp, 'Ben Beta')
        self.assertNotContains(resp, 'Hidden Student')
        self.assertNotContains(resp, 'Other CoordStud')
        self.assertNotContains(resp, 'st1@secret.edu')
        self.assertNotContains(resp, 'st2@secret.edu')

    def test_05_overview_stats_match_hand_calculation(self):
        from apps.school_admin.selectors import overview_stats
        stats = overview_stats(self.coord, today=self.today)
        self.assertEqual(stats['total_students'], 2)
        self.assertEqual(stats['completed'], 1)
        self.assertEqual(stats['behind'], 1)
        self.assertEqual(stats['inactive_7_days'], 1)
        self.assertEqual(stats['total_approved_hours'], __import__('decimal').Decimal('10.00'))
        self.assertEqual(len(stats['needs_attention']), 1)
        self.assertEqual(stats['needs_attention'][0]['full_name'], 'Ben Beta')

    def test_06_dashboard_renders_tiles_and_sections(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'School overview')
        self.assertContains(resp, 'Needs attention')
        self.assertContains(resp, self.sec1.invite_code)

    def test_07_search_by_name_student_id_and_company(self):
        self.client.force_login(self.coord)
        for q, expected, excluded in [
            ('Ana', 'Ana Alpha', 'Ben Beta'),
            ('2023-002', 'Ben Beta', 'Ana Alpha'),
            ('Acme', 'Ana Alpha', 'Ben Beta'),
        ]:
            resp = self.client.get(reverse('school_admin:students') + f'?q={q}')
            self.assertContains(resp, expected)
            self.assertNotContains(resp, excluded)

    def test_08_filter_by_section(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:students') + f'?section={self.sec1.pk}')
        self.assertContains(resp, 'Ana Alpha')
        self.assertNotContains(resp, 'Ben Beta')

    def test_09_filter_by_status_completed_behind_inactive(self):
        self.client.force_login(self.coord)
        r_comp = self.client.get(reverse('school_admin:students') + '?status=completed')
        self.assertContains(r_comp, 'Ana Alpha')
        self.assertNotContains(r_comp, 'Ben Beta')

        r_beh = self.client.get(reverse('school_admin:students') + '?status=behind')
        self.assertContains(r_beh, 'Ben Beta')
        self.assertNotContains(r_beh, 'Ana Alpha')

        r_inact = self.client.get(reverse('school_admin:students') + '?status=inactive')
        self.assertContains(r_inact, 'Ben Beta')
        self.assertNotContains(r_inact, 'Ana Alpha')

    def test_10_sort_by_percent_and_last_log(self):
        self.client.force_login(self.coord)
        r_pct = self.client.get(reverse('school_admin:students') + '?sort=percent')
        rows = list(r_pct.context['page_obj'].object_list)
        self.assertEqual([r['full_name'] for r in rows], ['Ana Alpha', 'Ben Beta'])

        r_last = self.client.get(reverse('school_admin:students') + '?sort=last_log')
        rows_last = list(r_last.context['page_obj'].object_list)
        self.assertEqual([r['full_name'] for r in rows_last], ['Ana Alpha', 'Ben Beta'])

    def test_11_invalid_query_params_ignored_safely(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:students') + '?section=abc&status=hacked&sort=drop_table')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context['page_obj'].object_list), 2)

    def test_12_csv_export_content_filters_and_injection_escaping(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:students_export'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(f'roster-{self.today:%Y-%m-%d}.csv', resp['Content-Disposition'])
        body = resp.content.decode('utf-8-sig')
        self.assertIn("'=EVIL_CO", body)
        self.assertIn('Ana Alpha', body)
        self.assertNotIn('Hidden Student', body)
        self.assertNotIn('st1@secret.edu', body)

        # Respects section filter
        resp_sec1 = self.client.get(reverse('school_admin:students_export') + f'?section={self.sec1.pk}')
        body_sec1 = resp_sec1.content.decode('utf-8-sig')
        self.assertIn('Ana Alpha', body_sec1)
        self.assertNotIn('Ben Beta', body_sec1)

    def test_13_student_with_no_placement_shows_no_placement(self):
        u_no = User.objects.create_user(username='st_no_pl', password='Password123!', first_name='No', last_name='Place')
        Profile.objects.create(user=u_no, student_id='2023-099', section=self.sec1, share_with_school=True)
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('school_admin:students'))
        self.assertContains(resp, 'No placement')

    def test_14_roster_constant_query_count_for_20_students(self):
        from apps.placement.models import OJTPlacement
        from apps.school_admin.selectors import roster
        from datetime import timedelta
        from decimal import Decimal

        with self.assertNumQueries(4):
            rows_2 = roster(self.coord, today=self.today)
        self.assertEqual(len(rows_2), 2)

        for i in range(18):
            u = User.objects.create_user(username=f'bulk_s_{i}', password='Password123!', first_name='Bulk', last_name=f'S{i}')
            Profile.objects.create(user=u, student_id=f'2024-{i:03d}', section=self.sec1, share_with_school=True)
            OJTPlacement.objects.create(
                user=u, company_name='Bulk Co', company_address='1 Main', supervisor_name='Sup',
                supervisor_email='s@bulk.test', required_hours=Decimal('400.00'),
                start_date=self.today - timedelta(days=5), end_date=self.today + timedelta(days=30),
            )

        with self.assertNumQueries(4):
            rows_20 = roster(self.coord, today=self.today)
        self.assertEqual(len(rows_20), 20)

    def test_15_create_section_and_view_detail(self):
        self.client.force_login(self.coord)
        resp = self.client.post(
            reverse('school_admin:sections'),
            {'name': 'BSCS 4C', 'term': 'OJT 2026'},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'BSCS 4C')
        self.assertTrue(Section.objects.filter(name='BSCS 4C', coordinator=self.coord).exists())

    def test_16_regenerate_code_changes_code_and_old_code_fails(self):
        old_code = self.sec1.invite_code
        self.client.force_login(self.coord)
        resp = self.client.post(reverse('school_admin:section_regenerate', args=[self.sec1.pk]), follow=True)
        self.assertEqual(resp.status_code, 200)
        self.sec1.refresh_from_db()
        self.assertNotEqual(self.sec1.invite_code, old_code)

        # Student cannot join with old code
        new_student = User.objects.create_user(username='st_new', password='Password123!')
        Profile.objects.create(user=new_student, role='student')
        self.client.force_login(new_student)
        join_old = self.client.post(reverse('school_admin:join'), {'invite_code': old_code, 'consent': 'on'}, follow=True)
        self.assertContains(join_old, 'Invalid code')

    def test_17_deactivate_section_blocks_join_and_reactivate_allows_join(self):
        self.client.force_login(self.coord)
        self.client.post(reverse('school_admin:section_toggle', args=[self.sec1.pk]))
        self.sec1.refresh_from_db()
        self.assertFalse(self.sec1.is_active)

        new_student = User.objects.create_user(username='st_deact', password='Password123!')
        Profile.objects.create(user=new_student, role='student')
        self.client.force_login(new_student)
        blocked = self.client.post(reverse('school_admin:join'), {'invite_code': self.sec1.invite_code, 'consent': 'on'}, follow=True)
        self.assertContains(blocked, 'Invalid code')

        self.client.force_login(self.coord)
        self.client.post(reverse('school_admin:section_toggle', args=[self.sec1.pk]))
        self.sec1.refresh_from_db()
        self.assertTrue(self.sec1.is_active)

        self.client.force_login(new_student)
        ok = self.client.post(reverse('school_admin:join'), {'invite_code': self.sec1.invite_code, 'consent': 'on'}, follow=True)
        self.assertContains(ok, 'Joined section')

    def test_18_empty_roster_state_links_to_sections(self):
        fresh_coord = User.objects.create_user(username='c_fresh', password='Password123!')
        Profile.objects.create(user=fresh_coord, role='coordinator')
        self.client.force_login(fresh_coord)
        resp = self.client.get(reverse('school_admin:students'))
        self.assertContains(resp, 'No students are sharing progress yet. Give them your section invite code.')
        self.assertContains(resp, reverse('school_admin:sections'))


class CoordinatorStudentDetailAndAuditTests(TestCase):
    def setUp(self):
        import datetime
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from apps.placement.models import OJTPlacement
        from apps.time_log.models import ActivityNote, SupervisorVerification, TimeLog

        self.today = timezone.localdate()
        self.coord = User.objects.create_user(username='a3_coord', password='Password123!')
        Profile.objects.create(user=self.coord, role='coordinator')

        self.other_coord = User.objects.create_user(username='a3_other_coord', password='Password123!')
        Profile.objects.create(user=self.other_coord, role='coordinator')

        self.sec = Section.objects.create(name='BSCS 4A', term='OJT 2026', coordinator=self.coord)
        self.other_sec = Section.objects.create(name='BSIT 4B', term='OJT 2026', coordinator=self.other_coord)

        self.student = User.objects.create_user(username='a3_stud', password='Password123!', first_name='Ana', last_name='Reyes')
        self.profile = Profile.objects.create(
            user=self.student, student_id='2023-101', course='BSCS', section=self.sec, share_with_school=True,
        )
        self.placement = OJTPlacement.objects.create(
            user=self.student, company_name='Acme Tech', company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro', supervisor_email='pedro@acme.example',
            required_hours=Decimal('100.00'), daily_hours=Decimal('8.00'), working_days='0,1,2,3,4,5,6',
            start_date=self.today - timedelta(days=30), end_date=self.today + timedelta(days=30),
        )
        self.log_approved = TimeLog.objects.create(
            placement=self.placement, log_date=self.today - timedelta(days=2),
            time_in=datetime.time(8, 0), time_out=datetime.time(17, 0), break_minutes=60,
            hours_computed=Decimal('8.00'), status='approved',
        )
        ActivityNote.objects.create(time_log=self.log_approved, description='SECRET_NOTE_SHOULD_NOT_SHOW')
        SupervisorVerification.objects.create(
            time_log=self.log_approved, verification_code='a3-tok-1', is_approved=True,
            approved_at=timezone.now(), decided_at=timezone.now(), decision='approved',
        )

        self.log_rejected = TimeLog.objects.create(
            placement=self.placement, log_date=self.today - timedelta(days=1),
            time_in=datetime.time(8, 0), time_out=datetime.time(12, 0), break_minutes=0,
            hours_computed=Decimal('4.00'), status='rejected',
        )
        SupervisorVerification.objects.create(
            time_log=self.log_rejected, verification_code='a3-tok-2', is_approved=False,
            decided_at=timezone.now(), decision='rejected', remarks='Missing afternoon hours.',
        )

        # Hidden student
        self.hidden_student = User.objects.create_user(username='a3_hidden', password='Password123!')
        self.hidden_profile = Profile.objects.create(
            user=self.hidden_student, section=self.sec, share_with_school=False,
        )

    def test_detail_renders_read_only_without_notes_and_creates_audit(self):
        from apps.school_admin.models import AuditLog

        self.client.force_login(self.coord)
        url = reverse('school_admin:student_detail', args=[self.profile.pk])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Ana Reyes')
        self.assertContains(resp, 'pedro@acme.example')
        self.assertContains(resp, 'Missing afternoon hours.')
        self.assertNotContains(resp, 'SECRET_NOTE_SHOULD_NOT_SHOW')
        self.assertNotContains(resp, '>Edit<')
        self.assertNotContains(resp, '>Delete<')

        self.assertTrue(
            AuditLog.objects.filter(
                coordinator=self.coord, student=self.student, action='view_student'
            ).exists()
        )

    def test_detail_and_report_blocked_for_non_visible_or_stopped_sharing_404(self):
        self.client.force_login(self.coord)
        self.assertEqual(
            self.client.get(reverse('school_admin:student_detail', args=[self.hidden_profile.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('school_admin:student_report', args=[self.hidden_profile.pk])).status_code,
            404,
        )

        # Other coordinator gets 404
        self.client.force_login(self.other_coord)
        self.assertEqual(
            self.client.get(reverse('school_admin:student_detail', args=[self.profile.pk])).status_code,
            404,
        )

        # Student stops sharing -> immediate 404 for self.coord
        self.profile.share_with_school = False
        self.profile.save(update_fields=['share_with_school'])
        self.client.force_login(self.coord)
        self.assertEqual(
            self.client.get(reverse('school_admin:student_detail', args=[self.profile.pk])).status_code,
            404,
        )

    def test_coordinator_post_to_student_log_urls_returns_404(self):
        self.client.force_login(self.coord)
        for url in [
            reverse('time_log:create'),
            reverse('time_log:edit', args=[self.log_approved.pk]),
            reverse('time_log:delete', args=[self.log_approved.pk]),
            reverse('time_log:clock_in'),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)

    def test_coordinator_pdf_approved_only_no_notes_no_report_row_and_audit(self):
        from apps.reports.models import Report
        from apps.school_admin.models import AuditLog

        self.client.force_login(self.coord)
        resp = self.client.post(reverse('school_admin:student_report', args=[self.profile.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(resp.content.startswith(b'%PDF'))
        # Does NOT create a student Report row
        self.assertEqual(Report.objects.count(), 0)
        # Records download_report audit
        self.assertTrue(
            AuditLog.objects.filter(
                coordinator=self.coord, student=self.student, action='download_report'
            ).exists()
        )

    def test_student_sees_recent_audit_entries_in_settings(self):
        self.client.force_login(self.coord)
        self.client.get(reverse('school_admin:student_detail', args=[self.profile.pk]))
        self.client.post(reverse('school_admin:student_report', args=[self.profile.pk]))

        self.client.force_login(self.student)
        settings_resp = self.client.get(reverse('user_settings:settings'))
        self.assertEqual(settings_resp.status_code, 200)
        self.assertContains(settings_resp, 'Recent views by your coordinator')
        self.assertContains(settings_resp, 'Viewed student')
        self.assertContains(settings_resp, 'Downloaded PDF report')

    def test_student_detail_constant_query_count_across_25_logs(self):
        import datetime
        from datetime import timedelta
        from decimal import Decimal
        from apps.time_log.models import TimeLog

        self.client.force_login(self.coord)
        url = reverse('school_admin:student_detail', args=[self.profile.pk])

        # First request (warms session/settings)
        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)

        with self.assertNumQueries(13):
            r1 = self.client.get(url)
            self.assertEqual(r1.status_code, 200)

        for i in range(3, 25):
            TimeLog.objects.create(
                placement=self.placement,
                log_date=self.today - timedelta(days=i),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                break_minutes=60,
                hours_computed=Decimal('8.00'),
                status='approved',
            )

        with self.assertNumQueries(13):
            r2 = self.client.get(url)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(len(r2.context['page_obj'].object_list), 20)

    def test_seed_demo_school_command_debug_guard_and_outputs(self):
        from io import StringIO
        from django.core.management import call_command, CommandError
        from django.test import override_settings
        from apps.school_admin.selectors import overview_stats

        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError):
                call_command('seed_demo_school')

        out = StringIO()
        with override_settings(DEBUG=True):
            call_command('seed_demo_school', stdout=out)
        self.assertIn("coordinator='coordinator'", out.getvalue())

        coord_user = User.objects.get(username='coordinator')
        self.assertTrue(is_coordinator(coord_user))
        stats = overview_stats(coord_user, today=self.today)
        self.assertEqual(stats['total_students'], 6)
        self.assertEqual(stats['completed'], 1)
        self.assertEqual(stats['on_track'], 2)
        self.assertEqual(stats['behind'], 2)
        self.assertEqual(stats['inactive_7_days'], 2)




