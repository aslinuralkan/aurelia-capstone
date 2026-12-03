# Usability test plan (WP10, objective O5)

Owner: Celil Korkut. Standard: ISO 9241-11:2018 (effectiveness, efficiency, satisfaction).

**Success criterion (O5):** at least 80% of participants add a book, write a note and see
recommendations within 2 minutes.

## Participants

* At least 5 volunteers (more if time allows), a mix of ages and backgrounds, including people
  outside engineering (risk R9).
* Informed consent before the session: what we record (task time, success, comments), that
  they can stop at any time, and that results are reported without names.
* Each participant gets a fresh test account created for the session. Delete all test
  accounts after the session (`DELETE /api/me` or the "Delete my account" button).

## Setup

* Run the stack with `docker compose up` and the demo catalog (`aurelia seed-db`).
* Use the real Sentence-BERT embedder if possible: `AURELIA_EXTRAS="--extra ml" AURELIA_EMBEDDER=sbert`.
* One facilitator, one note-taker with a stopwatch.

## Tasks

| # | Task (read aloud) | Success | Timed |
|---|---|---|---|
| T1 | "Create an account." | Reaches the recommendations screen | — |
| T2 | **Main task:** "Add a book you have read to your shelf, write one note about it, then look at your recommendations." | All three done | **Yes, limit 2 min** |
| T3 | "Rate two more books." | Ratings saved | Yes |
| T4 | "Find your note again and change it." | Note updated | Yes |
| T5 | "Download a copy of your data, then delete all your notes." | Export file saved, notes gone | Yes |

## Measures

* Effectiveness: task success rate per task.
* Efficiency: time on task (T2 against the 2-minute limit).
* Satisfaction: SUS questionnaire (10 items) plus two open questions:
  1. "Did the recommendations change after you wrote a note? Did that feel right?"
  2. "Would you trust this app with your reading notes? Why or why not?"
* Sanity check for risk R2: ask each participant to write 2–3 short notes about books they
  know; keep them only for the session (they are deleted with the account).

## Results template

| Participant | Age band | Background | T2 time (s) | T2 success | T3 | T4 | T5 | SUS | Comments |
|---|---|---|---|---|---|---|---|---|---|
| P1 | | | | | | | | | |
| P2 | | | | | | | | | |
| P3 | | | | | | | | | |
| P4 | | | | | | | | | |
| P5 | | | | | | | | | |

Report: share of participants meeting O5, median T2 time, mean SUS, and the main qualitative
findings with the number of participants.
