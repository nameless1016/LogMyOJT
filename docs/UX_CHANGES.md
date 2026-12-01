# UX & Accessibility Changes (Task F11)

## Global Shared Base (`templates/shared/`, `static/css/shared/`, `static/js/shared/`)
- **Favicon & Meta:** Added `static/images/shared/favicon.svg`, `<link rel="icon">`, `<meta name="description">`, and `display=swap` on Google Fonts in `base.html`.
- **No Theme Flash:** Added external `static/js/shared/theme.js` in `<head>` (zero inline JS) applying `dark-mode` to `<html>` from `localStorage` before first paint, synced with `UserSettings.dark_mode`.
- **Double-Post Guard:** Added `static/js/shared/forms.js` disabling POST form submit buttons (`"Saving..."`) to prevent duplicate submissions.
- **Accessibility (WCAG AA):**
  - Darkened `--stamp-text` (`#9E4618` light mode, `#F09A5E` dark mode) and muted text tokens for AA contrast on parchment and card surfaces.
  - Added skip-to-content link (`.skip-link` -> `#main-content`), semantic `<header>`, `<nav>`, `<main>`, and `<footer>` landmarks across `base_app.html` and `base_auth.html`.
  - Added global `:focus-visible` outlines, `@media (prefers-reduced-motion: reduce)`, `aria-live="polite"` / `role="alert"` on `messages.html`, and `44px` minimum tap targets on mobile buttons/tabs.
- **Custom Error Pages:** Added `templates/400.html`, `403.html`, `404.html`, and `500.html` extending `base_auth.html` without user-dependent tags.

## Screen-by-Screen Summary
1. **Login (`templates/login/login.html`):** Added Show/Hide password toggle (`.btn-toggle-password`), `autocomplete="username"` / `"current-password"`, skip link + `<main>` landmark, and submit guard.
2. **Register (`templates/register/register.html`):** Added Show/Hide password toggle, `autocomplete` (`family-name`, `given-name`, `username`, `email`, `new-password`), inline field errors, and submit guard.
3. **Dashboard (`templates/home/home.html`):** Added status icons (`✓`, `◷`, `✕`) alongside text in recent logs and pace banner, `role="progressbar"` with ARIA values, modal Escape/focus trap, and 44px mobile action buttons.
4. **Placement (`templates/placement/placement.html`):** Full `<label>` coverage, inline errors, Mon–Sun working-days checkboxes, and submit guard.
5. **Logs List (`templates/time_log/log_history.html`):** Added status icons (`✓`, `◷`, `✕`) next to status pills, responsive table-to-card stacking under 640px, accessible delete modal, and `aria-label` on row controls.
6. **Log Form (`templates/time_log/log_form.html`):** Inline errors, preserved inputs, break/note hints, and submit guard.
7. **Insights (`templates/time_log/insights.html`):** Inherits shared landmarks, AA contrast, and responsive card layout.
8. **Summary (`templates/summary/summary.html`):** Inline SVG bar chart paired with `.sr-only` text summary and accessible responsive table under 640px.
9. **Reports (`templates/reports/reports.html`):** Date range validation errors, empty-range feedback, responsive history table under 640px, and submit guard.
10. **Reminders (`templates/reminders/list.html`):** Unread indicator badge + text, action links, empty state, and `aria-label` on top-bar bell.
11. **Profile (`templates/profile/profile.html`):** Labels on all fields (`student_id`, `course`, `school`, `bio`), inline upload errors, account created date, and read-only placement card.
12. **Settings (`templates/user_settings/settings.html`):** Fetch toggle saves with error toast + switch revert on failure, `localStorage` dark-mode sync, and password + `DELETE` confirmation in Danger Zone.
13. **Supervisor Review & Portal (`templates/verification/review.html`, `portal.html`, `portal_history.html`):** Minimal mobile-first landmarks, sticky bottom action bar on phones, disclaimer footer, and double-submit button disabling.
