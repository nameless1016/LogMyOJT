# Manual QA Checklist — LogMyOJT

Use this checklist to verify every end-to-end user journey in a browser.

| # | Journey | Steps | Expected Result |
| --- | --- | --- | --- |
| 1 | **Register** | Open `/register/`, fill name, username, email, password (≥ 8 chars), submit. | Account created, user logged in, redirected to `/` with welcome/setup state. |
| 2 | **Placement** | Open `/placement/`, enter company, address, supervisor name/email, required hours (`480`), daily hours (`8`), working days, start/end dates, submit. | Placement saved; Dashboard `/` shows company, target hours, and pace banner. |
| 3 | **Manual Time Log** | Click `+ Log Hours` on `/` (or visit `/logs/new/`), enter valid date, time in/out, break, note, submit. | Redirected to `/logs/`, entry appears with `pending` status and exact `Decimal` hours. |
| 4 | **Clock In / Clock Out** | Click **Clock In** on `/`, then click **Clock Out**. | Open log created with `Open` badge; Clock Out sets `time_out` and calculates net hours. |
| 5 | **Edit Log** | On `/logs/`, click **Edit** on a `pending` or `rejected` row, change times/note, save. | Updated hours/note saved; `rejected` log returns to `pending`; `approved` logs show `🔒 Locked` with no Edit button. |
| 6 | **Delete Log** | On `/logs/`, click **Delete** on a non-approved row and confirm in modal. | Entry removed; Dashboard totals update immediately. |
| 7 | **Request Approval** | On `/logs/`, click **Request approval** on a closed `pending` row (or select multiple + **Request approval for selected**). | Status chip `Awaiting supervisor` + `Copy link` appear; email with `/verify/<token>/` and `/supervisor/access/...` printed to console. |
| 8 | **Approve via Link** | Open `/verify/<token>/` in a private/incognito window (no login), click **Approve**. | Shows `Thank you` page; `/logs/` entry turns `approved` and locked; reopening the same link shows `"This link is not valid or has expired."` |
| 9 | **Supervisor Portal Bulk Approve** | With two students using the same `supervisor_email`, open `/supervisor/access/<signed_token>/` from the console email. | `/supervisor/` lists both students grouped by week; selecting entries and clicking **Approve selected** approves all selected entries in one action. |
| 10 | **Reject via Link / Portal** | Open a pending `/verify/<token>/` link, try rejecting with < 5 chars (blocked), then reject with ≥ 5-char remarks. | Validation error shown for short remarks; valid rejection sets log to `rejected`, saves remarks, and creates a student reminder. |
| 11 | **Summary & CSV** | Open `/summary/`, switch between **Weekly** and **Monthly**, click **Export CSV**. | Weekly/monthly totals match sum of closed logs; zero-log periods show `0.00 h`; CSV opens cleanly in Excel with formula-prefix escaping. |
| 12 | **PDF Report** | Open `/reports/`, pick a valid range within placement dates, toggle options, click **Generate & Download PDF**. | Multi-page PDF downloads (`%PDF`) with student/placement info, wrapped notes, totals, weekly summary, signature lines, and disclaimer footer; saved in **Past Reports**. |
| 13 | **Reminders** | Run `python manage.py send_reminders` (or load `/`), then click the top-bar bell icon. | Bell badge shows unread count; `/reminders/` lists reminders with action links, **Mark read**, and **Mark all read**. |
| 14 | **Settings** | Open `/settings/`, toggle **Dark mode** / **In-app reminders**, set **Default break** (`45`), **Reminder time**, and **Time format** (`24-hour`), save. | Dark mode applies without reload flash; `/logs/new/` prefills `45`; times on `/` and `/logs/` display in 24-hour format; **Download my data** exports own JSON. |
| 15 | **Delete Account** | In `/settings/` Danger Zone, enter wrong password (blocked), then correct password + `DELETE` and submit. | Redirected to `/login/` with flash confirmation; user, placements, logs, notes, reminders, and profile photo are completely removed. |
