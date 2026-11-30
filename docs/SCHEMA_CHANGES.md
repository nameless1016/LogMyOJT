# Schema Changes Log

| Table | Column / Constraint | Type | Reason |
| --- | --- | --- | --- |
| `time_log` | `break_minutes` | `PositiveSmallIntegerField (default=0)` | Store unpaid break minutes per shift for accurate Decimal net hour calculation. |
| `time_log` | `unique_log_per_day` | `UniqueConstraint (placement, log_date)` | Enforce at most one time log entry per placement per day. |
