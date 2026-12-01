# School Coordinator Portal — LogMyOJT

## 1. Creating a Coordinator Account
Coordinator accounts **cannot** be created through public `/register/` or edited via `/profile/`. Promote an existing user with the management command:

```bash
python manage.py make_coordinator <username>
# To demote back to student:
python manage.py make_coordinator <username> --revoke
```

For local demos (`DEBUG=True` only), seed a coordinator (`username='coordinator'`, one-time password printed to stdout), 1 section, and 6 consenting students across all pace states:

```bash
python manage.py seed_demo_school
```

---

## 2. How Students Join & Consent
1. A coordinator creates a `Section` at `/school/sections/` and shares the 8-character `invite_code` (uppercase letters/digits without `O`, `0`, `I`, `1`).
2. A student opens `/settings/` → **School** card, enters the invite code, and must check **"I agree to share this with my coordinator"**.
3. At any time, the student can toggle **Share my progress** off (immediately hiding them from `students_visible_to(coordinator)`) or click **Leave section** (clearing `section` and `share_with_school=False`).

---

## 3. What Coordinators Can and Cannot See
All coordinator queries pass through `students_visible_to(coordinator)` (`section__coordinator=coordinator` AND `share_with_school=True`).

**Coordinators CAN see:**
- Student name, student ID, course, and section
- Active placement company, address, supervisor name & email, required hours, and dates
- Logged, approved, pending, rejected, remaining hours, percent, pace status, and last log date
- Read-only time log dates, times, hours, status, verified date, and rejection remarks
- Approved-only, note-free coordinator PDF reports (`/school/students/<id>/report/`)
- CSV roster export (`/school/students/export.csv`)

**Coordinators CANNOT see or do:**
- Students who have not joined their section or have **Share my progress** turned off (`404`)
- Student email addresses or profile photos in the roster/CSV
- Student daily `ActivityNote` descriptions (never shown on screen or included in coordinator PDFs)
- Any student mutation actions (no edit, delete, or supervisor approve buttons; POSTing to student log URLs returns `404`)

---

## 4. Audit Log Transparency
Every sensitive coordinator action writes an `AuditLog` record (`db_table='audit_log'`):
- `view_student` — when opening `/school/students/<id>/`
- `download_report` — when downloading `/school/students/<id>/report/` (does **not** create a `Report` row in the student's own history)
- `export_roster` — when exporting `/school/students/export.csv`

Students can see the last 10 `AuditLog` entries for their account (timestamp + action) in `/settings/` → **School** → **Recent views by your coordinator**.
