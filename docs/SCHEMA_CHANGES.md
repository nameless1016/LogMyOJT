# Schema Changes Log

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
