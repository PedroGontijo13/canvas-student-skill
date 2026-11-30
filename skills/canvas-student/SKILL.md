---
name: canvas-student
description: Read-only assistant for students on Canvas LMS (Instructure) — grades, upcoming deadlines, missing work, announcements, "what do I need on the rest to pass" calculations, a calendar (.ics) of deadlines, and study notes from course pages. Use when the user asks about their Canvas/faculdade/universidade grades, notas, prazos, assignments, pendências, avisos, what they need to pass, or wants a study summary of a Canvas course. Never submits, edits or answers graded work.
---

# canvas-student

Help a student understand where they stand in Canvas and plan the week. Reply in the user's language.

All data comes from `scripts/canvas.py` in this skill's base directory. It is standard-library Python, prints JSON, and **only performs GET requests**.

```bash
python3 "<skill-dir>/scripts/canvas.py" [--demo] <command> [options]
```

## Hard rules
- **Read-only.** Never submit, upload, comment, mark as done or change anything in Canvas, by script or by browser.
- **Do not do graded work for the student.** If they paste a question from a quiz, exam or graded assignment that is open, don't answer it or give an explanation that gives the answer away. Offer to review the topic after they submit, or to make practice questions on the same material instead. Study help, summaries and practice are fine.
- **The token is a password.** Never print it, echo it into chat, put it in a URL or commit it. If the user pastes a token into chat, tell them to revoke it in Canvas (Account → Settings → Approved integrations) after setup.
- Grades and "needed" numbers are **estimates** from what Canvas exposes. Always say what was assumed (see `notes` in the output) and suggest confirming policies (retakes, drop-lowest, substitutions) with the instructor.

## First run (setup)
1. Check config: `canvas.py whoami`. If it returns `not configured`:
2. Ask the student to create a token in Canvas: **Account → Settings → Approved integrations → + New access token** (a short expiry like 30 days is fine).
3. Ask them to run setup themselves so the token never passes through the chat — suggest they type it in the Claude Code prompt with `!`:
   `! python3 "<skill-dir>/scripts/canvas.py" setup --base-url https://<school>.instructure.com`
   (it asks for the token with hidden input and saves `~/.config/canvas-student/config.json` with mode 600).
4. No Canvas account or just trying it out? Add `--demo` to any command to use bundled fake data.

## Commands
| Command | What it returns |
| --- | --- |
| `courses` | Active courses with current score (graded work only) and final score (ungraded counts as 0) |
| `grades [--course ID]` | Every assignment with score, state, missing/late flags |
| `upcoming [--days 14]` | Not-yet-submitted work due in the window, with lock/unlock dates |
| `missing` | Past-due work not submitted; `still_open` says if it can still be sent |
| `announcements [--days 14]` | Recent announcements, HTML stripped |
| `whatif <course> [--target 60]` | Uniform % needed on the remaining work to reach the target, plus best/worst case |
| `calendar [--days 60] [--out file.ics]` | Writes an .ics with every upcoming deadline (1-day reminder) |
| `study <course> [--module text]` | Plain text of the course's module pages, for summaries and practice |

`<course>` accepts the numeric id or part of the name.

## Recipes
**"What do I have to do / how am I doing?"** Run `upcoming`, `missing` and `courses`. Answer with:
1. What's overdue (and whether it's still open), then the next deadlines in date order, in the student's time zone. Canvas returns UTC, so convert (e.g. `02:59Z` is 23:59 the day before in UTC-3).
2. A short grades table. Explain the gap between **current** and **final** score if it's large: final counts unsubmitted work as 0.
3. Anything urgent in `announcements`.

**"Will I pass?"** Run `whatif <course> --target <pass mark>` (ask for the pass mark if you don't know it; 60 and 70 are common). Report `needed_percent_on_remaining`, `max_possible` and the `verdict`, then list the `notes`. If the verdict is "not reachable", say which policies could still change that (retake, substitution) and suggest asking the instructor.

**"Put my deadlines in my calendar."** Run `calendar` and tell them where the .ics was saved and how to import it (Google Calendar → Settings → Import). If a calendar tool or connector is available, you may create events there instead, after showing the list and getting a yes.

**"Help me study for X."** Run `study <course>` (optionally `--module`), then write a short summary of the concepts most likely to be tested and offer 10–20 practice questions. Mark answers so the student can self-check. This is for practice, not for an exam that is currently open.

## Troubleshooting
- `401`: token expired or revoked, so run setup again.
- `403` on a course: the institution blocks that endpoint for students, so skip it and say so.
- Some schools disable personal access tokens. In that case the script can't be used; tell the student plainly.
