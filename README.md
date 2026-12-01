# LogMyOJT

A digital OJT / internship logbook built with Django 6.1, PostgreSQL (Supabase) / SQLite, and ReportLab. Students track daily hours, monitor pace toward required hours, send tokenized verification links to company supervisors, view weekly/monthly summaries, and export coordinator-ready PDF reports.

---

## Scope & Features (14 Scope Items)
1. **Authentication & Security:** Login, registration, password reset, `django-axes` brute-force lockout, CSP headers.
2. **Active OJT Placement:** Company, supervisor contact, required hours, daily shift target, working days (Mon–Sun), and date-range validation (`apps/placement`).
3. **Time Log CRUD & Clock In/Out:** Manual entry, Clock In / Clock Out, Decimal `ROUND_HALF_UP` hour math, unpaid break deduction, one-log-per-day constraint, and date-range filtering (`apps/time_log`).
4. **Activity Notes & Insights:** 1:1 daily accomplishment notes, SQL JOIN history table, and SQL Subquery insights (above-average days & missing notes).
5. **Approval Status Locking:** New/edited logs default to `pending`; `approved` logs are locked from editing/deletion.
6. **Digital Supervisor Verification:** Tokenized one-time `/verify/<token>/` links (14-day expiry), 24h resend cooldown, bulk request emails, and IP rate limiting (`apps/verification`).
7. **Passwordless Supervisor Portal:** 7-day signed `/supervisor/access/<signed_token>/` links with 12-hour session, multi-intern grouping by student/week, bulk approve/reject, and 60-day read-only history.
8. **Dashboard & Pace Engine:** Live conditional `Sum` totals (`Logged`, `Approved`, `Pending`, `Remaining`, `Percent`), progress bar, and pure `compute_pace` status alerts (`apps/placement/pace.py`, `apps/home`).
9. **Reminders & Notifications:** Idempotent daily/missing-timeout/pace reminders, top-bar unread bell badge, lazy dashboard generation, and `send_reminders` management command (`apps/reminders`).
10. **Weekly & Monthly Summary:** Live period totals synced to `ProgressSummary`, inline SVG bar chart, and formula-escaped Excel CSV export (`apps/summary`).
11. **Coordinator PDF Reports:** Multi-page ReportLab PDF with Unicode font support, wrapped notes, totals, weekly summary, signature lines, and past report downloads (`apps/reports`).
12. **Profile & Academic Info:** Student ID, course, school, account created date, active placement card, and sanitized Pillow photo uploads (`apps/user_profile`).
13. **Settings & Account Controls:** Dark mode (flash-free), email/in-app notification toggles, reminder cutoff time, default break prefill, 12h/24h time format, JSON data export, and cascading account deletion (`apps/user_settings`).
14. **Deployment & QA Tooling:** `/healthz/` probe, WhiteNoise static files, Supabase S3 media storage, CI workflow, isolation/tally tests, and manual QA checklist.

---

## Roles
- **Student:** Authenticated user managing their own placement, time logs, verification requests, summaries, PDF reports, profile, and settings (all queries owner-scoped; cross-user access returns `404`). Students can optionally join a coordinator's `Section` with an invite code and explicit consent, toggle sharing on/off, leave at any time, and inspect `"Recent views by your coordinator"` in `/settings/`.
- **Supervisor:** Unauthenticated company mentor reviewing individual `/verify/<token>/` links or using the passwordless `/supervisor/` portal via signed email link.
- **School Admin / Coordinator:** Promoted via `python manage.py make_coordinator <username>` (never via public registration). Views consenting students in their own sections at `/school/`, monitors pace/inactivity, exports formula-safe CSV rosters, and downloads approved-only, note-free coordinator PDFs (every view/download/export is recorded in `AuditLog`). See [`docs/SCHOOL_ADMIN.md`](docs/SCHOOL_ADMIN.md).

---

## Architecture (Vertical Slicing)

```text
config/                 # Project settings, root urls.py, CSP middleware, WSGI/ASGI
apps/
  home/                 # Student dashboard + /healthz/
  login/                # Sign-in, logout, password reset/change
  register/             # Student registration
  placement/            # OJTPlacement CRUD + pure pace.py engine
  time_log/             # TimeLog & ActivityNote CRUD, clock in/out, JOIN/SUBQUERY selectors
  verification/         # Supervisor verification links + passwordless supervisor portal
  reminders/            # In-app reminders, context processor, send_reminders & send_test_email
  summary/              # Weekly/Monthly ProgressSummary sync, SVG chart, CSV export
  reports/              # ReportLab PDF generation + stored Report downloads
  user_profile/         # Student Profile + Pillow-sanitized avatar uploads
  user_settings/        # Preferences, AJAX toggles, time_format filter, JSON export, account delete
templates/              # Shared bases (base.html, base_app.html, base_auth.html), 400/403/404/500, feature templates
static/                 # Feature-scoped CSS/JS + shared theme.js, forms.js, favicon.svg
tests/                  # Cross-user 404 isolation suite (test_isolation.py)
docs/                   # DEPLOY.md, MANUAL_QA.md, SCHEDULING.md, SCHEMA_CHANGES.md, UX_CHANGES.md
```

---

## Local Setup (Windows / macOS / Linux)

1. **Clone and create a virtual environment:**
   ```bash
   git clone <repo-url>
   cd LogMyOJT
   python -m venv venv
   ```
2. **Activate the virtual environment:**
   - **Windows (PowerShell/CMD):** `venv\Scripts\activate` (executable is `venv\Scripts\python.exe`)
   - **macOS / Linux:** `source venv/bin/activate` (executable is `venv/bin/python`)
3. **Install dependencies and configure environment:**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env   # On Windows CMD: copy .env.example .env
   ```
4. **Migrate and run locally (SQLite fallback works out of the box):**
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/`.

---

## Environment Variables

| Variable | Default / Dev | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Dev fallback | Required cryptographic key when `DJANGO_DEBUG=False`. |
| `DJANGO_DEBUG` | `True` (dev) | Enables debug mode; set `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated allowed hostnames. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `http://localhost:8000,...` | Trusted origins with scheme for CSRF checks. |
| `SITE_URL` | `http://localhost:8000` | Base URL used in verification/portal emails (never trusts `Host`). |
| `DATABASE_URL` | *(empty → SQLite)* | Supabase PostgreSQL Session Pooler URI. |
| `EMAIL_BACKEND` | Console backend (dev) | Use `django.core.mail.backends.smtp.EmailBackend` in prod. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` | Local/Gmail defaults | SMTP configuration for outgoing emails. |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_S3_REGION_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | *(empty → local `media/`)* | Supabase Storage private S3 bucket credentials for production media. |
| `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_SECURE_HSTS_PRELOAD` | `True`, `3600`, `True` | Production HTTPS/HSTS security headers. |

---

## Running Tests & Commands
- **Run full test suite:**
  ```bash
  python manage.py test
  ```
- **Run with coverage (install `requirements-dev.txt` first):**
  ```bash
  pip install -r requirements-dev.txt
  coverage run --source=apps manage.py test
  coverage report
  ```
- **Send daily reminders (see [`docs/SCHEDULING.md`](docs/SCHEDULING.md)):**
  ```bash
  python manage.py send_reminders
  ```
- **Test email configuration:**
  ```bash
  python manage.py send_test_email you@example.com
  ```

---

## Deployment
See [`docs/DEPLOY.md`](docs/DEPLOY.md) for Render (`render.yaml`, `Procfile`, `runtime.txt`) and Supabase Storage S3 setup.

---

## Limitations
- **Individual use per student:** Designed for one student per account; no multi-tenant school admin portal beyond Django `/admin/`.
- **Web application only:** No native iOS/Android app or offline sync.
- **Digital verification only:** Supervisor approval links are a simple digital confirmation, not a legally binding e-signature.
- **No biometric / GPS clock:** Clock In / Clock Out records server local time (`Asia/Manila`) without hardware biometric or geofence verification.
