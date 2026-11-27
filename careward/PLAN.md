# Careward Plan

Snapshot copy, Nov 27, 2026. The live, editable version is the Careward Plan doc on claude.ai (pinned in the sidebar): https://claude.ai/artifact/1rhqfkikJdUG9VgZnwWuFc. Update that one; refresh this copy when you want a saved version here.

## Where things stand

The practice prototype works end to end: a DON enters one F880 citation, assigns one corrective action, and verifies the employee's checklist. All data is fictional (Bluff Ridge Care Center, Godfrey, Illinois).

- **App:** [Careward prototype](https://claude.ai/artifact/TQgKRsNmycziu5RGnggzqL). Add `#admin` for the DON view, `#staff` for the employee view.
- **Code and test guide:** this `careward/` folder (`index.html`, `README.md`).
- **Demo accounts:** Dana Whitfield, RN (DON, PIN 1111); Marcus Reyes, CNA (nights, 2222); Priya Shah, LPN (nights, 3333); Tom Alvarez, CNA (days, 4444).
- **Simulated:** sign-in, staff-only access (screen-only), and reminders (not built). "Who did it" is the demo account, not the real person.
- **Before the two-person test:** share the app with your wife as Contributor.

## Next steps

The two-person test (steps 3–5) matters most this week; it will teach more than anything else here.

### This week: test what you have

- [ ] **1. Solo run (10 minutes).** On the laptop, go through it as Dana, then as Marcus (sign out between). Then tap Start a new practice case.
- [ ] **2. Share** the app with your wife as Contributor (Share menu). Share the plan too if she should edit it.
- [ ] **3. Two-person test.** She is the DON on the laptop, you are Marcus on your phone. Tell her only: "A practice survey cited us for F880. Enter it, assign the fix to Marcus on nights, and sign off when he's done." No coaching.
- [ ] **4. Note problems as they happen** with the "Note a problem with Careward" box, every time either of you hesitates.
- [ ] **5. Same-day debrief (15 minutes).** Tap Copy record, read the notes, and answer: Where did each of us get stuck? What would a real DON want that isn't there? Would a night-shift CNA really do this on a phone?

### Next 1–2 weeks: get outside eyes (roadmap weeks 1–2)

- [ ] **6. Show it to one local DON or administrator.** Watch them use it instead of demoing it. Ask whether it would save follow-up time, and what they do today instead.
- [ ] **7. Bring a sample invoice.** Ask which vendor causes the most billing headaches. That picks the target for the weeks 6–8 vendor check.

### Then: build on what you learned

- [ ] **8. Pick the next two improvements** from the test notes and mark them In progress. Default unless the test says otherwise: real sign-in (6) and a full corrective-action plan (7).
- [ ] **9. Bring the results back to Claude.** Paste the copied record or test notes into the chat to turn them into fixes and update the plan.

### Start early

- [ ] **10. Begin privacy and security questions now** (improvement 16). Find out whether a pilot facility will expect a business associate agreement (BAA) and what hosting it accepts. The answers shape how sign-in and storage get built.

## Upcoming improvements (6–16)

Items 6–12 make Careward usable by a real facility; the test results set their order. Items 13–16 are the larger roadmap work.

| # | Improvement | Why it matters | Roadmap weeks | Status |
| --- | --- | --- | --- | --- |
| 6 | Real sign-in (secure email link per employee) | Makes "who did it" real and truly limits staff to their own work | 3–5 | Not started |
| 7 | Full corrective-action plan: several tasks and staff per citation, plus ongoing audits | Surveyors expect ongoing monitoring, not one fix | 3–5 | Not started |
| 8 | Dashboard of all open tasks, overdue and awaiting review first | DON sees what needs attention at a glance | 3–5 | Not started |
| 9 | Staff list the DON can edit (name, role, shift) | Replaces the four built-in demo people | 3–5 | Not started |
| 10 | Photo proof (sign-in sheet, restock log) | Stronger evidence than typed text | 3–5 | Not started |
| 11 | Email reminders: on assignment, before due, and to the DON when ready to review | Staff don't have to remember to check | 3–5 | Not started |
| 12 | Printable record (PDF) that matches the dashboard | For the survey binder | 3–5 | Not started |
| 13 | Keep each facility's records separate | Required before a second building signs up | 9–10 | Not started |
| 14 | Policy review: procedure beside Illinois and federal requirements, with source and effective date | Weeks 6–8 roadmap goal | 6–8 | Not started |
| 15 | Vendor check: contract rate vs invoice, flag overcharge, record credit | Weeks 6–8 roadmap goal | 6–8 | Not started |
| 16 | Privacy and security review (hosting, access, whether a BAA is needed) | Must be done before any real resident or staff data | 11–12 | Not started |

## 12-week roadmap

The week 5 milestone (one staff assignment the DON can verify) works in practice form; the next gate is the two-person test.

| Weeks | Goal | Milestone or measure | Status |
| --- | --- | --- | --- |
| 1–2 | Draw the workflow and start the prototype. Walk through one sample citation and one sample invoice. Sketch Intake, Policy Review, Assign Tasks, My Tasks, DON Dashboard. Get feedback from a local DON or administrator. | Sketches reviewed by a local DON | In progress |
| 3–5 | Citation-to-verification workflow: enter a citation, draft a corrective-action plan, assign staff tasks; staff respond by phone or workstation; leaders see overdue tasks, review evidence, export a record | One completed staff assignment the DON can verify | In progress |
| 6–8 | Policy review beside verified Illinois and federal requirements (source, effective date, DON approves or edits). One vendor check: contract rate vs invoice, flag overcharge, record credit. Manual entry and correction of fields read from documents. | One policy and one invoice reviewed end to end | Not started |
| 9–10 | Test with real users and practice data, without coaching. Check staff see only their own work, facility records stay separate, reminders reach the right person, export matches the dashboard. | DON and staff member finish without coaching | Not started |
| 11–12 | Prepare the first local facility: onboarding, fix blockers, start a 60-day paid pilot in Madison, St. Clair, or Jersey County | Pilot at $299/month; renewal at $399 per facility per month. Measure follow-up time, on-time completion, support needed. | Not started |
| After pilot | Expand on what customers use: phone-photo intake, local citation trends, rule-change alerts, vendor renewals, rental billing, maintenance, training records. Staff app with push notifications later. Return to Careward Nurse Academy after a renewal. | First renewal | Not started |

## Done: improvements 1–5

All five are built and live in the app as of Nov 27, 2026.

| # | Improvement | What it does | Status |
| --- | --- | --- | --- |
| 1 | Help text on each screen | One plain line under each heading, field and main button saying what to do and what happens next | Done |
| 2 | Confirmation after each action | A green banner, such as "Assigned to Marcus. It is on his phone now" or "Sent to Dana for review" | Done |
| 3 | Due time, not just a date | DON sets a due time (default 6:00 AM, end of night shift); overdue uses the date and time | Done |
| 4 | Preview the employee's screen | DON can see the employee's phone screen before assigning, and anytime after | Done |
| 5 | Test notes | "Note a problem with Careward" box on both views; notes are timestamped, kept after Start over, and included in the copied record | Done |
