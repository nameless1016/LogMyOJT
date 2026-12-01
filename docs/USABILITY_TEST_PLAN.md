# Usability Test Plan — LogMyOJT

## 1. Goals
- Measure whether students who have completed or are currently taking OJT/practicum can complete core LogMyOJT workflows without assistance.
- Identify navigation, labeling, form-validation, or mobile-layout friction across the 5 primary tasks.
- Establish a baseline System Usability Scale (SUS) score (target: **≥ 75**) and fix any severity 1–2 usability defects before final submission.

---

## 2. Participants
- **Count:** 10 participants
- **Profile:** College students or recent graduates who have completed an OJT / internship placement and are familiar with tracking daily internship hours.
- **Session format:** 15–20 minutes per participant, moderated (in-person or screen-shared), tested on both desktop (`1280px`) and mobile (`360px`) viewports using a seeded or fresh test account.

---

## 3. Consent Note (Read & Confirm Before Starting)
> "Thank you for helping test LogMyOJT. Today we are testing the application, not you—there are no wrong answers. With your permission, I will take written notes on how you navigate the screens and record task completion times and any errors you encounter. Your name will not appear in any report; you will be identified only as Participant P1–P10. You may stop at any time. Do you agree to participate?"

---

## 4. Test Tasks & Success Criteria

| Task # | Task Prompt Given to Participant | Success Criteria |
| --- | --- | --- |
| **T1** | "Set up your OJT placement for Acme Tech (480 required hours, 8 hours/day, Mon–Fri)." | Participant locates `/placement/` (or dashboard setup), submits valid placement details without assistance, and sees the active placement on `/`. |
| **T2** | "Log today's OJT hours from 08:00 AM to 05:00 PM with a 60-minute break and a short activity note." | Participant creates a closed log via `+ Log Hours` or `/logs/new/`, net hours compute as `8.00`, and status shows `pending` on `/logs/`. |
| **T3** | "Send today's time log to your supervisor for digital approval." | Participant clicks **Request approval** on `/logs/`, sees the `Awaiting supervisor` status chip, and can locate/copy the review link. |
| **T4** | "Find out how many hours you still need to complete your OJT and whether you are on pace." | Participant reads **Remaining** hours and the pace banner on `/` within 15 seconds without asking the facilitator. |
| **T5** | "Download a PDF report of your logged hours for your OJT coordinator." | Participant opens `/reports/` (via dashboard or **Reports** tab), selects a valid date range, and downloads a non-empty PDF file. |

---

## 5. Facilitator Script

### Introduction (2 minutes)
- "Hi, thanks for joining! Today I'll ask you to try 5 short tasks in LogMyOJT, a digital OJT logbook."
- "Please think aloud as you go—tell me what you expect a button to do, or if anything feels confusing."
- "Remember, if something is hard to find, that's feedback for the app, not on you. Ready to start?"

### During Each Task
- Read the task prompt once verbatim.
- **Do not** point to buttons or explain labels unless the participant is stuck for > 90 seconds (mark as *Assisted* or *Failed* if help is needed).
- Note: time taken, clicks/detours, hesitation points, and any error messages hit.

### Wrap-Up (3 minutes)
- "Thank you! That's all 5 tasks. Please fill out this short 10-question usability survey and 5 open questions so we can improve the app."
- Share the Google Form link built from [`docs/USABILITY_SURVEY.md`](USABILITY_SURVEY.md).
