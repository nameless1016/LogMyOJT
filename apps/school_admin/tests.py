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

