# Scheduling Daily OJT Reminders

The `send_reminders` management command generates daily reminders (`daily_reminder`, `missing_timeout`, and `pace_alert`) for active students with an OJT placement and emails users who have `email_notifications` enabled in Settings.

```bash
python manage.py send_reminders
```

---

## Windows Task Scheduler

Run daily at 5:00 PM (`Asia/Manila`):

1. Open **Task Scheduler** → **Create Basic Task**.
2. Name it `LogMyOJT Daily Reminders`, choose **Daily**, and set the start time to `17:00`.
3. Choose **Start a program**:
   - **Program/script:** `C:\Users\user\Documents\GitHub\LogMyOJT\venv\Scripts\python.exe`
   - **Add arguments:** `manage.py send_reminders`
   - **Start in:** `C:\Users\user\Documents\GitHub\LogMyOJT`

Or create it from an elevated Command Prompt:

```bat
schtasks /Create /TN "LogMyOJT Daily Reminders" /TR "\"C:\Users\user\Documents\GitHub\LogMyOJT\venv\Scripts\python.exe\" manage.py send_reminders" /SC DAILY /ST 17:00
```

---

## Linux Cron

Add a daily cron entry (e.g. `crontab -e`) running at 5:00 PM server time (ensure `TZ=Asia/Manila` or adjust the hour to match UTC):

```cron
0 17 * * * cd /path/to/LogMyOJT && /path/to/LogMyOJT/venv/bin/python manage.py send_reminders >> /var/log/logmyojt_reminders.log 2>&1
```
