# Schema Changes Log

Final schema additions applied beyond the initial ERD baseline (all live in the database and tracked in Django migrations):

| Table | Column / Constraint | Type | Reason |
| --- | --- | --- | --- |
| `time_log` | `break_minutes` | `PositiveSmallIntegerField (default=0)` | Store unpaid break minutes per shift for accurate Decimal net hour calculation. |
| `time_log` | `unique_log_per_day` | `UniqueConstraint (placement, log_date)` | Enforce at most one time log entry per placement per day. |
| `supervisor_verification` | `verification_code` | `CharField (max_length=64, unique=True)` | Expand token column from 50 to 64 chars to store 43-char URL-safe tokens. |
| `supervisor_verification` | `expires_at` | `DateTimeField (null=True, blank=True)` | Expiration timestamp (14 days from send) for supervisor review links. |
| `supervisor_verification` | `sent_at` | `DateTimeField (null=True, blank=True)` | Timestamp when the verification request email was sent (used for 24h resend cooldown). |
| `supervisor_verification` | `decided_at` | `DateTimeField (null=True, blank=True)` | Timestamp when the supervisor approved or rejected the entry. |
| `supervisor_verification` | `remarks` | `TextField (blank=True, default='')` | Optional approval note or required rejection reason from the supervisor. |
| `supervisor_verification` | `decision` | `CharField (max_length=10, default='pending')` | Tracks verification state (`pending`, `approved`, `rejected`) for single-use locking. |
| `ojt_placement` | `daily_hours` | `DecimalField (max_digits=4, decimal_places=2, default=8)` | Target working hours per day used for pace calculations. |
| `ojt_placement` | `working_days` | `CharField (max_length=13, default='0,1,2,3,4')` | Comma-separated weekday indices (`0`=Mon..`6`=Sun) for pace calculations. |
| `profile` | `student_id` | `CharField (max_length=30, blank=True)` | Student ID number displayed on generated OJT PDF reports. |
| `profile` | `course` | `CharField (max_length=100, blank=True)` | Degree/course displayed on generated OJT PDF reports. |
| `profile` | `school` | `CharField (max_length=150, blank=True)` | School/university name displayed on generated OJT PDF reports. |
| `user_settings` | `reminder_time` | `TimeField (default=17:00)` | Local time cutoff after which daily reminders trigger. |
| `user_settings` | `in_app_reminders` | `BooleanField (default=True)` | Controls whether daily/pace in-app reminders are generated. |
| `user_settings` | `default_break_minutes` | `PositiveSmallIntegerField (default=0)` | Default unpaid break minutes prefilled on new time log forms. |
| `user_settings` | `time_format` | `CharField (max_length=3, default='12h')` | Preferred time display format (`12h` or `24h`). |
| `section` | `section` (new table) | `name, term, invite_code, coordinator_id, is_active, created_at` | Stores OJT class sections and unique invite codes for school coordinators. |
| `profile` | `role` | `CharField (max_length=12, default='student')` | Distinguishes `student` and `coordinator` accounts. |
| `profile` | `section_id` | `ForeignKey (section, null=True, SET_NULL)` | Links a student profile to their enrolled OJT section. |
| `profile` | `share_with_school` | `BooleanField (default=False)` | Explicit student consent flag controlling coordinator visibility. |
| `audit_log` | `audit_log` (new table) | `coordinator_id, student_id, action, created_at` | Records coordinator read/export actions for student transparency. |
