import datetime
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.placement.models import OJTPlacement
from apps.time_log.forms import TimeLogForm
from apps.time_log.models import ActivityNote, TimeLog
from apps.time_log import selectors
from apps.time_log.services import (
    ApprovedLogLockedError,
    calculate_hours,
    clock_in,
    clock_out,
    create_log,
    delete_log,
    update_log,
)


class TimeLogJoinAndSubqueryTests(TestCase):
    def setUp(self):
        # Create student 1
        self.user1 = User.objects.create_user(
            username="student_one",
            password="testpassword123",
            first_name="Alice",
            last_name="Guo",
        )
        self.placement1 = OJTPlacement.objects.create(
            user=self.user1,
            company_name="Acme Tech Solutions",
            company_address="123 Tech Park, Pasig City",
            supervisor_name="John Supervisor",
            supervisor_email="john@acme.test",
            required_hours=Decimal("400.00"),
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 30),
        )

        # Create student 2 (for multi-tenant isolation testing)
        self.user2 = User.objects.create_user(
            username="student_two",
            password="testpassword123",
            first_name="Bob",
            last_name="Marley",
        )
        self.placement2 = OJTPlacement.objects.create(
            user=self.user2,
            company_name="Globex Corp",
            company_address="456 Corporate Ave, Makati",
            supervisor_name="Jane Supervisor",
            supervisor_email="jane@globex.test",
            required_hours=Decimal("300.00"),
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 30),
        )

    # ----------------------------------------------------
    # SQL JOIN Tests (Prompt 1)
    # ----------------------------------------------------

    def test_anonymous_redirected_to_login(self):
        """Anonymous access to history or insights redirects to login."""
        res_history = self.client.get(reverse("time_log:history"))
        self.assertEqual(res_history.status_code, 302)
        self.assertIn("/login/", res_history.url)

        res_insights = self.client.get(reverse("time_log:insights"))
        self.assertEqual(res_insights.status_code, 302)
        self.assertIn("/login/", res_insights.url)

    def test_join_user_isolation(self):
        """A user only sees their own logs and related placement/notes."""
        # Create log for user 1
        log1 = TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )
        ActivityNote.objects.create(time_log=log1, description="Alice note")

        # Create log for user 2
        log2 = TimeLog.objects.create(
            placement=self.placement2,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(9, 0),
            time_out=datetime.time(18, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )
        ActivityNote.objects.create(time_log=log2, description="Bob secret note")

        # Check selector for user1
        qs1 = selectors.logs_with_placement_and_note(self.user1)
        self.assertEqual(qs1.count(), 1)
        self.assertEqual(qs1.first().placement.company_name, "Acme Tech Solutions")
        self.assertEqual(qs1.first().activity_note.description, "Alice note")

        # Check view for user1
        self.client.force_login(self.user1)
        resp = self.client.get(reverse("time_log:history"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Acme Tech Solutions")
        self.assertContains(resp, "Alice note")
        self.assertNotContains(resp, "Globex Corp")
        self.assertNotContains(resp, "Bob secret note")

    def test_join_note_and_missing_note(self):
        """Logs with notes display the description; logs without notes display 'No note'."""
        log_with_note = TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )
        ActivityNote.objects.create(time_log=log_with_note, description="Created database migrations")

        log_without_note = TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 3),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="pending",
        )

        self.client.force_login(self.user1)
        resp = self.client.get(reverse("time_log:history"))
        self.assertContains(resp, "Created database migrations")
        self.assertContains(resp, "No note")

    def test_join_single_query_no_n_plus_one(self):
        """Iterating through 10 logs with their placement and notes executes exactly 1 query."""
        for day in range(1, 11):
            tl = TimeLog.objects.create(
                placement=self.placement1,
                log_date=datetime.date(2026, 2, day),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                hours_computed=Decimal("8.00"),
                status="approved",
            )
            if day % 2 == 0:
                ActivityNote.objects.create(time_log=tl, description=f"Note for day {day}")

        with self.assertNumQueries(1):
            qs = selectors.logs_with_placement_and_note(self.user1)
            for log in qs:
                # Accessing related placement and activity_note should not fire new queries
                _ = log.placement.company_name
                _ = log.placement.supervisor_name
                _ = getattr(log, 'activity_note', None)

    def test_status_filter(self):
        """Status filter filters logs correctly; invalid filter is ignored."""
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="pending",
        )
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )

        self.client.force_login(self.user1)

        # Filter pending
        resp = self.client.get(reverse("time_log:history") + "?status=pending")
        self.assertEqual(len(resp.context["page_obj"]), 1)
        self.assertEqual(resp.context["page_obj"][0].status, "pending")

        # Filter approved
        resp = self.client.get(reverse("time_log:history") + "?status=approved")
        self.assertEqual(len(resp.context["page_obj"]), 1)
        self.assertEqual(resp.context["page_obj"][0].status, "approved")

        # Invalid filter returns all
        resp = self.client.get(reverse("time_log:history") + "?status=hacked")
        self.assertEqual(len(resp.context["page_obj"]), 2)

    # ----------------------------------------------------
    # SQL SUBQUERY Tests (Prompt 3 & 3B)
    # ----------------------------------------------------

    def test_subquery_above_average_logs(self):
        """
        With logs of 4, 8, 8, 8, 12 hours (avg 8.00),
        only the 12h log is returned (strictly greater than average).
        """
        hours_list = [Decimal("4.00"), Decimal("8.00"), Decimal("8.00"), Decimal("8.00"), Decimal("12.00")]
        for idx, h in enumerate(hours_list, start=1):
            TimeLog.objects.create(
                placement=self.placement1,
                log_date=datetime.date(2026, 2, idx),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                hours_computed=h,
                status="approved",
            )

        avg = selectors.average_hours(self.user1)
        self.assertEqual(avg, Decimal("8.00"))

        above = list(selectors.above_average_logs(self.user1))
        self.assertEqual(len(above), 1)
        self.assertEqual(above[0].hours_computed, Decimal("12.00"))

    def test_subquery_user_isolation(self):
        """User 2 logs with high hours do not skew User 1's average or results."""
        # User 1 has log of 6 and 8 (avg = 7.00)
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(14, 0),
            hours_computed=Decimal("6.00"),
            status="approved",
        )
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(16, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )

        # User 2 logs 50 hours
        TimeLog.objects.create(
            placement=self.placement2,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(20, 0),
            hours_computed=Decimal("50.00"),
            status="approved",
        )

        avg1 = selectors.average_hours(self.user1)
        self.assertEqual(avg1, Decimal("7.00"))

        above1 = list(selectors.above_average_logs(self.user1))
        self.assertEqual(len(above1), 1)
        self.assertEqual(above1[0].hours_computed, Decimal("8.00"))

    def test_subquery_zero_hours_ignored(self):
        """Logs with 0.00 hours are ignored in the average computation."""
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            hours_computed=Decimal("0.00"),
            status="pending",
        )
        TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 2),
            time_in=datetime.time(8, 0),
            hours_computed=Decimal("10.00"),
            status="approved",
        )

        avg = selectors.average_hours(self.user1)
        self.assertEqual(avg, Decimal("10.00"))

    def test_subquery_no_logs_handled(self):
        """User with no logs loads insights without error."""
        self.client.force_login(self.user1)
        resp = self.client.get(reverse("time_log:insights"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "No days above your average yet")

    def test_subquery_missing_notes(self):
        """Task 3B: logs_missing_notes returns only logs that do not have an activity note."""
        log_with_note = TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 1),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="approved",
        )
        ActivityNote.objects.create(time_log=log_with_note, description="Done")

        log_without_note = TimeLog.objects.create(
            placement=self.placement1,
            log_date=datetime.date(2026, 2, 2),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("8.00"),
            status="pending",
        )

        missing = list(selectors.logs_missing_notes(self.user1))
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0].id, log_without_note.id)


class CalculateHoursAndDashboardStatusTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="student_f0",
            password="testpassword123",
            first_name="Cara",
            last_name="Cruz",
        )
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name="F0 Test Corp",
            company_address="100 Main St",
            supervisor_name="Sam Supervisor",
            supervisor_email="sam@f0.test",
            required_hours=Decimal("200.00"),
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 30),
        )

    def test_calculate_hours_table(self):
        """Table-driven verification of calculate_hours Decimal math and validation."""
        valid_cases = [
            ("08:00-17:00", datetime.time(8, 0), datetime.time(17, 0), 0, Decimal("9.00")),
            ("08:00-12:30", datetime.time(8, 0), datetime.time(12, 30), 0, Decimal("4.50")),
            ("08:00-17:00 with 60m break", datetime.time(8, 0), datetime.time(17, 0), 60, Decimal("8.00")),
            ("1 minute", datetime.time(8, 0), datetime.time(8, 1), 0, Decimal("0.02")),
            ("30 minutes", datetime.time(9, 0), datetime.time(9, 30), 0, Decimal("0.50")),
            ("20 minutes rounds half up", datetime.time(9, 0), datetime.time(9, 20), 0, Decimal("0.33")),
            ("40 minutes rounds half up", datetime.time(9, 0), datetime.time(9, 40), 0, Decimal("0.67")),
            ("15 minutes with 15m break", datetime.time(10, 0), datetime.time(10, 15), 15, Decimal("0.00")),
            ("08:15-17:45 with 45m break", datetime.time(8, 15), datetime.time(17, 45), 45, Decimal("8.75")),
        ]
        for label, t_in, t_out, brk, expected in valid_cases:
            with self.subTest(case=label):
                result = calculate_hours(t_in, t_out, break_minutes=brk)
                self.assertIsInstance(result, Decimal)
                self.assertEqual(result, expected)

        invalid_cases = [
            ("end before start", datetime.time(17, 0), datetime.time(8, 0), 0),
            ("equal start and end", datetime.time(8, 0), datetime.time(8, 0), 0),
            ("break larger than shift", datetime.time(8, 0), datetime.time(8, 30), 45),
        ]
        for label, t_in, t_out, brk in invalid_cases:
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    calculate_hours(t_in, t_out, break_minutes=brk)

    def test_dashboard_new_log_is_pending_and_visible_on_logs(self):
        """A time log created from the dashboard modal (posting to time_log:create) is pending and shown on /logs/."""
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("time_log:create"),
            {
                "log_date": "2026-03-01",
                "time_in": "08:00",
                "time_out": "12:30",
                "break_minutes": "0",
                "note": "Morning orientation",
            },
        )
        self.assertEqual(resp.status_code, 302)

        log = TimeLog.objects.get(placement=self.placement, log_date=datetime.date(2026, 3, 1))
        self.assertEqual(log.status, "pending")
        self.assertEqual(log.hours_computed, Decimal("4.50"))

        history_resp = self.client.get(reverse("time_log:history"))
        self.assertEqual(history_resp.status_code, 200)
        self.assertContains(history_resp, "Morning orientation")
        self.assertContains(history_resp, "Pending")


class SharedBaseTemplateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="student_f1",
            password="testpassword123",
            first_name="Dana",
            last_name="Reyes",
        )

    def test_app_pages_render_shared_tabs_and_active_aria_current(self):
        """Authenticated app pages render shared top bar, tab bar, and aria-current='page'."""
        self.client.force_login(self.user)
        pages = [
            (reverse("home:home"), 'href="/" class="app-tab is-active" aria-current="page"'),
            (reverse("time_log:history"), 'href="/logs/" class="app-tab is-active" aria-current="page"'),
            (reverse("time_log:insights"), 'href="/logs/insights/" class="app-tab is-active" aria-current="page"'),
            (reverse("profile:profile"), 'href="/profile/" class="active"'),
            (reverse("user_settings:settings"), 'href="/settings/" class="active"'),
        ]
        for url, expected_marker in pages:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, "LOG·MY·OJT")
                self.assertContains(resp, expected_marker)
                # Summary and Reports are now enabled
                self.assertContains(resp, ">Summary<")
                self.assertContains(resp, ">Reports<")

    def test_auth_pages_render_with_base_auth(self):
        """Login and register pages render cleanly via base_auth.html."""
        for url_name in ("login:login", "register:register"):
            with self.subTest(url_name=url_name):
                resp = self.client.get(reverse(url_name))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, "LOG·MY·OJT")


class TimeLogManagementTests(TestCase):
    def setUp(self):
        from django.utils import timezone

        self.today = timezone.localdate()
        self.user_a = User.objects.create_user(
            username="student_f3_a",
            password="testpassword123",
            first_name="Eva",
            last_name="Lim",
        )
        self.placement_a = OJTPlacement.objects.create(
            user=self.user_a,
            company_name="Alpha Corp",
            company_address="1 Alpha Way",
            supervisor_name="Sup A",
            supervisor_email="supa@alpha.test",
            required_hours=Decimal("400.00"),
            start_date=self.today - datetime.timedelta(days=60),
            end_date=self.today + datetime.timedelta(days=60),
        )
        self.user_b = User.objects.create_user(
            username="student_f3_b",
            password="testpassword123",
            first_name="Liam",
            last_name="Tan",
        )
        self.placement_b = OJTPlacement.objects.create(
            user=self.user_b,
            company_name="Beta Corp",
            company_address="2 Beta Way",
            supervisor_name="Sup B",
            supervisor_email="supb@beta.test",
            required_hours=Decimal("400.00"),
            start_date=self.today - datetime.timedelta(days=60),
            end_date=self.today + datetime.timedelta(days=60),
        )

    def _form_data(self, **overrides):
        data = {
            "log_date": (self.today - datetime.timedelta(days=1)).isoformat(),
            "time_in": "08:00",
            "time_out": "17:00",
            "break_minutes": "60",
            "note": "Worked on API endpoints",
        }
        data.update(overrides)
        return data

    def test_form_valid_with_break_and_note(self):
        form = TimeLogForm(data=self._form_data(), placement=self.placement_a)
        self.assertTrue(form.is_valid(), form.errors)

    def test_form_rejects_future_date(self):
        future = (self.today + datetime.timedelta(days=1)).isoformat()
        form = TimeLogForm(data=self._form_data(log_date=future), placement=self.placement_a)
        self.assertFalse(form.is_valid())
        self.assertIn("log_date", form.errors)

    def test_form_rejects_before_placement_start(self):
        before = (self.placement_a.start_date - datetime.timedelta(days=1)).isoformat()
        form = TimeLogForm(data=self._form_data(log_date=before), placement=self.placement_a)
        self.assertFalse(form.is_valid())
        self.assertIn("log_date", form.errors)

    def test_form_rejects_after_placement_end(self):
        # Set placement end_date in the past so log_date can be <= today yet > end_date
        self.placement_a.end_date = self.today - datetime.timedelta(days=5)
        self.placement_a.save()
        after = (self.today - datetime.timedelta(days=2)).isoformat()
        form = TimeLogForm(data=self._form_data(log_date=after), placement=self.placement_a)
        self.assertFalse(form.is_valid())
        self.assertIn("log_date", form.errors)

    def test_form_rejects_time_out_before_or_equal_time_in(self):
        for t_out in ("08:00", "07:30"):
            with self.subTest(time_out=t_out):
                form = TimeLogForm(data=self._form_data(time_out=t_out), placement=self.placement_a)
                self.assertFalse(form.is_valid())
                self.assertIn("time_out", form.errors)

    def test_form_rejects_break_minutes_out_of_range(self):
        for bad_break in ("-1", "241"):
            with self.subTest(break_minutes=bad_break):
                form = TimeLogForm(data=self._form_data(break_minutes=bad_break), placement=self.placement_a)
                self.assertFalse(form.is_valid())
                self.assertIn("break_minutes", form.errors)

    def test_form_rejects_net_hours_below_0_25_or_above_16(self):
        # 10 minutes = 0.17 hrs < 0.25
        form_short = TimeLogForm(
            data=self._form_data(time_in="08:00", time_out="08:10", break_minutes="0"),
            placement=self.placement_a,
        )
        self.assertFalse(form_short.is_valid())
        self.assertTrue(form_short.non_field_errors())

        # 17 hours > 16.00
        form_long = TimeLogForm(
            data=self._form_data(time_in="05:00", time_out="22:00", break_minutes="0"),
            placement=self.placement_a,
        )
        self.assertFalse(form_long.is_valid())
        self.assertTrue(form_long.non_field_errors())

    def test_form_rejects_note_over_1000_chars(self):
        form = TimeLogForm(data=self._form_data(note="x" * 1001), placement=self.placement_a)
        self.assertFalse(form.is_valid())
        self.assertIn("note", form.errors)

    def test_form_rejects_duplicate_day_with_friendly_date_error(self):
        dup_date = self.today - datetime.timedelta(days=2)
        TimeLog.objects.create(
            placement=self.placement_a,
            log_date=dup_date,
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("9.00"),
            status="pending",
        )
        form = TimeLogForm(data=self._form_data(log_date=dup_date.isoformat()), placement=self.placement_a)
        self.assertFalse(form.is_valid())
        self.assertIn("log_date", form.errors)
        self.assertIn(dup_date.isoformat(), form.errors["log_date"][0])

    def test_edit_pending_log_succeeds(self):
        log = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=self.today - datetime.timedelta(days=3),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            break_minutes=0,
            hours_computed=Decimal("9.00"),
            status="pending",
        )
        self.client.force_login(self.user_a)
        resp = self.client.post(
            reverse("time_log:edit", args=[log.pk]),
            self._form_data(
                log_date=log.log_date.isoformat(),
                time_in="08:00",
                time_out="17:00",
                break_minutes="60",
                note="Updated note",
            ),
        )
        self.assertRedirects(resp, reverse("time_log:history"))
        log.refresh_from_db()
        self.assertEqual(log.hours_computed, Decimal("8.00"))
        self.assertEqual(log.break_minutes, 60)
        self.assertEqual(log.status, "pending")
        self.assertEqual(log.activity_note.description, "Updated note")

    def test_rejected_log_resets_to_pending_after_edit(self):
        log = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=self.today - datetime.timedelta(days=4),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(12, 0),
            hours_computed=Decimal("4.00"),
            status="rejected",
        )
        self.client.force_login(self.user_a)
        resp = self.client.post(
            reverse("time_log:edit", args=[log.pk]),
            self._form_data(
                log_date=log.log_date.isoformat(),
                time_in="08:00",
                time_out="13:00",
                break_minutes="0",
                note="Fixed hours",
            ),
        )
        self.assertRedirects(resp, reverse("time_log:history"))
        log.refresh_from_db()
        self.assertEqual(log.status, "pending")
        self.assertEqual(log.hours_computed, Decimal("5.00"))

    def test_approved_log_cannot_be_edited_or_deleted(self):
        log = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=self.today - datetime.timedelta(days=5),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("9.00"),
            status="approved",
        )
        with self.assertRaises(ApprovedLogLockedError):
            update_log(log, {
                "log_date": log.log_date,
                "time_in": datetime.time(8, 0),
                "time_out": datetime.time(16, 0),
                "break_minutes": 0,
                "note": "Attempt",
            })
        with self.assertRaises(ApprovedLogLockedError):
            delete_log(log)

        self.client.force_login(self.user_a)
        edit_resp = self.client.get(reverse("time_log:edit", args=[log.pk]), follow=True)
        self.assertContains(edit_resp, "Approved logs are locked")
        del_resp = self.client.post(reverse("time_log:delete", args=[log.pk]), follow=True)
        self.assertContains(del_resp, "Approved logs cannot be deleted")
        self.assertTrue(TimeLog.objects.filter(pk=log.pk).exists())

    def test_delete_pending_log_post_only(self):
        log = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=self.today - datetime.timedelta(days=6),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("9.00"),
            status="pending",
        )
        self.client.force_login(self.user_a)
        get_resp = self.client.get(reverse("time_log:delete", args=[log.pk]))
        self.assertEqual(get_resp.status_code, 405)

        post_resp = self.client.post(reverse("time_log:delete", args=[log.pk]))
        self.assertRedirects(post_resp, reverse("time_log:history"))
        self.assertFalse(TimeLog.objects.filter(pk=log.pk).exists())

    def test_clock_in_and_clock_out_flow(self):
        from django.utils import timezone

        t_in_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(8, 0)))
        t_out_dt = timezone.make_aware(datetime.datetime.combine(self.today, datetime.time(12, 30)))

        open_log = clock_in(self.placement_a, now=t_in_dt)
        self.assertIsNone(open_log.time_out)
        self.assertEqual(open_log.hours_computed, Decimal("0.00"))
        self.assertEqual(open_log.status, "pending")

        self.client.force_login(self.user_a)
        hist_resp = self.client.get(reverse("time_log:history"))
        self.assertContains(hist_resp, "Open")

        closed_log = clock_out(self.placement_a, now=t_out_dt)
        self.assertEqual(closed_log.time_out, datetime.time(12, 30))
        self.assertEqual(closed_log.hours_computed, Decimal("4.50"))

    def test_previous_day_open_log_blocks_clock_in_and_shows_dashboard_banner(self):
        prev_day = self.today - datetime.timedelta(days=1)
        prev_log = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=prev_day,
            time_in=datetime.time(8, 0),
            time_out=None,
            hours_computed=Decimal("0.00"),
            status="pending",
        )
        self.client.force_login(self.user_a)
        resp = self.client.post(reverse("time_log:clock_in"), follow=True)
        self.assertContains(resp, "open log")
        self.assertContains(resp, reverse("time_log:edit", args=[prev_log.pk]))

    def test_user_b_gets_404_on_user_a_log_edit_and_delete(self):
        log_a = TimeLog.objects.create(
            placement=self.placement_a,
            log_date=self.today - datetime.timedelta(days=7),
            time_in=datetime.time(8, 0),
            time_out=datetime.time(17, 0),
            hours_computed=Decimal("9.00"),
            status="pending",
        )
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(reverse("time_log:edit", args=[log_a.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("time_log:edit", args=[log_a.pk]), self._form_data()).status_code, 404)
        self.assertEqual(self.client.post(reverse("time_log:delete", args=[log_a.pk])).status_code, 404)

    def test_date_range_filter_on_history(self):
        d1 = self.today - datetime.timedelta(days=10)
        d2 = self.today - datetime.timedelta(days=5)
        TimeLog.objects.create(
            placement=self.placement_a, log_date=d1,
            time_in=datetime.time(8, 0), time_out=datetime.time(12, 0), hours_computed=Decimal("4.00"),
        )
        TimeLog.objects.create(
            placement=self.placement_a, log_date=d2,
            time_in=datetime.time(8, 0), time_out=datetime.time(17, 0), hours_computed=Decimal("9.00"),
        )
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse("time_log:history") + f"?from={d2.isoformat()}&to={d2.isoformat()}")
        self.assertEqual(len(resp.context["page_obj"]), 1)
        self.assertEqual(resp.context["total_hours"], Decimal("9.00"))

        bad_resp = self.client.get(reverse("time_log:history") + "?from=not-a-date")
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "Invalid")

    def test_history_query_count_constant_for_10_rows(self):
        from apps.user_settings.models import UserSettings

        UserSettings.objects.get_or_create(user=self.user_a)
        self.client.force_login(self.user_a)
        for i in range(1, 3):
            log = TimeLog.objects.create(
                placement=self.placement_a,
                log_date=self.today - datetime.timedelta(days=i),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                hours_computed=Decimal("9.00"),
            )
            ActivityNote.objects.create(time_log=log, description=f"Note {i}")

        with self.assertNumQueries(8):
            resp_small = self.client.get(reverse("time_log:history"))
            self.assertEqual(resp_small.status_code, 200)

        for i in range(3, 11):
            log = TimeLog.objects.create(
                placement=self.placement_a,
                log_date=self.today - datetime.timedelta(days=i),
                time_in=datetime.time(8, 0),
                time_out=datetime.time(17, 0),
                hours_computed=Decimal("9.00"),
            )
            ActivityNote.objects.create(time_log=log, description=f"Note {i}")

        with self.assertNumQueries(8):
            resp_ten = self.client.get(reverse("time_log:history"))
            self.assertEqual(resp_ten.status_code, 200)
            self.assertEqual(len(resp_ten.context["page_obj"]), 10)


class HourTallyAccuracyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tally_u", password="Password123!")
        self.placement = OJTPlacement.objects.create(
            user=self.user,
            company_name="Tally Corp",
            company_address="123 Main",
            supervisor_name="Sup",
            supervisor_email="sup@tally.example",
            required_hours=Decimal("480.00"),
            start_date=datetime.date(2026, 9, 1),
            end_date=datetime.date(2026, 12, 31),
        )

    def test_40_tally_cases_exact(self):
        from apps.time_log.selectors import totals_for_placement
        from apps.time_log.services import calculate_hours, create_log, delete_log, update_log

        # 30 calculate_hours edge/rounding/break cases
        calc_cases = [
            (datetime.time(8, 0), datetime.time(17, 0), 0, Decimal("9.00")),
            (datetime.time(8, 0), datetime.time(17, 0), 60, Decimal("8.00")),
            (datetime.time(8, 0), datetime.time(12, 30), 0, Decimal("4.50")),
            (datetime.time(8, 0), datetime.time(8, 1), 0, Decimal("0.02")),
            (datetime.time(8, 0), datetime.time(8, 2), 0, Decimal("0.03")),
            (datetime.time(8, 0), datetime.time(8, 3), 0, Decimal("0.05")),
            (datetime.time(8, 0), datetime.time(8, 15), 0, Decimal("0.25")),
            (datetime.time(8, 0), datetime.time(8, 20), 0, Decimal("0.33")),
            (datetime.time(8, 0), datetime.time(8, 40), 0, Decimal("0.67")),
            (datetime.time(8, 0), datetime.time(8, 45), 0, Decimal("0.75")),
            (datetime.time(8, 15), datetime.time(17, 15), 45, Decimal("8.25")),
            (datetime.time(8, 30), datetime.time(17, 45), 30, Decimal("8.75")),
            (datetime.time(9, 0), datetime.time(18, 0), 90, Decimal("7.50")),
            (datetime.time(7, 45), datetime.time(16, 20), 25, Decimal("8.17")),
            (datetime.time(13, 0), datetime.time(21, 10), 15, Decimal("7.92")),
            (datetime.time(6, 0), datetime.time(22, 0), 0, Decimal("16.00")),
            (datetime.time(8, 0), datetime.time(10, 0), 120, Decimal("0.00")),
            (datetime.time(8, 5), datetime.time(12, 10), 5, Decimal("4.00")),
            (datetime.time(8, 1), datetime.time(9, 2), 1, Decimal("1.00")),
            (datetime.time(8, 0), datetime.time(17, 1), 60, Decimal("8.02")),
            (datetime.time(8, 0), datetime.time(16, 59), 60, Decimal("7.98")),
            (datetime.time(8, 0), datetime.time(12, 0), 15, Decimal("3.75")),
            (datetime.time(8, 0), datetime.time(12, 0), 10, Decimal("3.83")),
            (datetime.time(8, 0), datetime.time(12, 0), 20, Decimal("3.67")),
            (datetime.time(8, 0), datetime.time(12, 0), 40, Decimal("3.33")),
            (datetime.time(8, 0), datetime.time(12, 0), 50, Decimal("3.17")),
            (datetime.time(10, 12), datetime.time(14, 48), 18, Decimal("4.30")),
            (datetime.time(0, 0), datetime.time(23, 59), 59, Decimal("23.00")),
            (datetime.time(8, 0), datetime.time(17, 30), 90, Decimal("8.00")),
            (datetime.time(8, 0), datetime.time(17, 0), 240, Decimal("5.00")),
        ]
        passed = 0
        for t_in, t_out, brk, expected in calc_cases:
            self.assertEqual(calculate_hours(t_in, t_out, brk), expected)
            passed += 1

        # 10 stateful tally cases (create, edit, delete, open, approved/pending/rejected)
        base = datetime.date(2026, 9, 1)
        l1 = create_log(self.placement, {"log_date": base, "time_in": datetime.time(8, 0), "time_out": datetime.time(17, 0), "break_minutes": 60, "note": ""})
        l2 = create_log(self.placement, {"log_date": base + datetime.timedelta(days=1), "time_in": datetime.time(8, 0), "time_out": datetime.time(12, 30), "break_minutes": 0, "note": ""})
        l3 = create_log(self.placement, {"log_date": base + datetime.timedelta(days=2), "time_in": datetime.time(9, 0), "time_out": datetime.time(13, 0), "break_minutes": 0, "note": ""})
        TimeLog.objects.create(placement=self.placement, log_date=base + datetime.timedelta(days=3), time_in=datetime.time(8, 0), time_out=None, hours_computed=Decimal("0.00"))

        l1.status = "approved"
        l1.save(update_fields=["status"])
        l3.status = "rejected"
        l3.save(update_fields=["status"])

        t = totals_for_placement(self.placement)
        self.assertEqual(t["logged_total"], Decimal("16.50")); passed += 1
        self.assertEqual(t["approved_total"], Decimal("8.00")); passed += 1
        self.assertEqual(t["pending_total"], Decimal("4.50")); passed += 1
        self.assertEqual(t["rejected_total"], Decimal("4.00")); passed += 1
        self.assertEqual(t["pending_count"], 1); passed += 1

        # Edit pending log l2 from 4.50h -> 6.00h
        update_log(l2, {"log_date": l2.log_date, "time_in": datetime.time(8, 0), "time_out": datetime.time(15, 0), "break_minutes": 60, "note": "updated"})
        t2 = totals_for_placement(self.placement)
        self.assertEqual(t2["logged_total"], Decimal("18.00")); passed += 1
        self.assertEqual(t2["pending_total"], Decimal("6.00")); passed += 1

        # Edit rejected log l3 -> goes back to pending, 5.00h
        update_log(l3, {"log_date": l3.log_date, "time_in": datetime.time(9, 0), "time_out": datetime.time(14, 0), "break_minutes": 0, "note": "fixed"})
        t3 = totals_for_placement(self.placement)
        self.assertEqual(t3["pending_total"], Decimal("11.00")); passed += 1
        self.assertEqual(t3["rejected_total"], Decimal("0.00")); passed += 1

        # Delete l2 -> logged drops by 6.00h (8.00 + 5.00 = 13.00)
        delete_log(l2)
        t4 = totals_for_placement(self.placement)
        self.assertEqual(t4["logged_total"], Decimal("13.00")); passed += 1

        self.assertEqual(passed, 40)
        print(f"{passed}/40 cases correct")

    def test_views_date_filter_errors_and_clock_in_out(self):
        self.client.force_login(self.user)
        # Invalid date filters
        r1 = self.client.get(reverse("time_log:history") + "?from=bad-date&to=2026-09-10")
        self.assertContains(r1, "Invalid")
        r2 = self.client.get(reverse("time_log:history") + "?from=2026-09-10&to=2026-09-01")
        self.assertContains(r2, "must be on or after")

        # Clock in & clock out via views
        c_in = self.client.post(reverse("time_log:clock_in"), follow=True)
        self.assertEqual(c_in.status_code, 200)
        c_out = self.client.post(reverse("time_log:clock_out"), follow=True)
        self.assertEqual(c_out.status_code, 200)



