# Work plan for Capstone II (15 weeks, 288 person-hours)

From proposal Section 4. AA = Aslınur Alkan (data and evaluation lead), BS = Baran Salış
(modeling and backend lead), CK = Celil Korkut (project management, user research, privacy,
usability, planning lead). (R) marks the person responsible.

## Work packages and where they live in the repo

| WP | Work package | Weeks | AA | BS | CK | Total | Repo |
|---|---|---|---|---|---|---|---|
| WP1 | Project management and reporting | 1–15 | 4 | 4 | 22 (R) | 30 | this file, [risks.md](risks.md) |
| WP2 | User research and interface design | 1–6 | 0 | 6 | 16 (R) | 22 | `src/aurelia/web/`, [usability-test.md](usability-test.md) |
| WP3 | Data feasibility and preparation | 1–4 | 20 (R) | 4 | 2 | 26 | `pipeline/goodreads.py`, `aurelia prepare`, `aurelia count-eligible` |
| WP4 | Baselines B0 to B2 | 3–6 | 14 (R) | 8 | 0 | 22 | `recommender/algorithms.py`, `evaluation/` |
| WP5 | Embeddings and note signal | 5–8 | 6 | 16 (R) | 0 | 22 | `embeddings.py`, `aurelia embed` |
| WP6 | Hybrid and re-ranking | 7–10 | 10 | 14 (R) | 0 | 24 | `algorithms.py` (H1, H2), `runner.tune_weights` |
| WP7 | Backend and three screens | 6–11 | 6 | 22 (R) | 4 | 32 | `catalog/ shelf/ notes/ users/ recommender/router.py`, `web/`, `alembic/` |
| WP8 | Privacy and security | 4–12 | 3 | 7 | 14 (R) | 24 | [privacy.md](privacy.md), `tests/test_api.py` |
| WP9 | Evaluation and load test | 10–13 | 28 (R) | 6 | 0 | 34 | `evaluation/runner.py`, `loadtest/` |
| WP10 | Usability test and market validation | 11–14 | 2 | 4 | 22 (R) | 28 | [usability-test.md](usability-test.md) |
| WP11 | Final report and demo | 13–15 | 6 | 6 | 12 (R) | 24 | `reports/`, final report |
| | **Total** | | **99** | **97** | **92** | **288** | |

Critical path: **WP3 → WP4 → WP5 → WP6 → WP9 → WP11.**
Parallel: WP2 with WP3, WP7 with WP5–WP6, WP8 with almost everything.
Load: about 6–7 hours per person per week.

## Milestones

| | Week | Milestone | Done when |
|---|---|---|---|
| M1 | 4 | Data decision | `aurelia count-eligible` run on the chosen subset; go / reduce-scope decision written down |
| M2 | 6 | Baseline results | B0–B2 report on real data |
| M3 | 8 | First measured effect of notes | with/without-notes comparison at 3 seeds |
| M4 | 11 | Working app with three screens | `docker compose up` works; deletion tests pass on PostgreSQL |
| M5 | 13 | Evaluation and load test done | final `report.md` with CIs; Locust p95 recorded |
| M6 | 15 | Final report | submitted on the BAU Engineering Portal |

## Status of the scaffold (created 2026-12-03)

Already in place, ready to be tested and refined on real data:

- [x] Schema, migrations, Docker Compose (WP7.1)
- [x] API for catalog, shelf, notes, recommendations, export and delete (WP7.2, WP7.4)
- [x] Three screens, Turkish/English (WP7.3; to be revised after WP2 interviews)
- [x] B0, B1, B2, H1, H2 with and without notes (WP4, WP5, WP6 code)
- [x] Cold-start protocol, metrics, bootstrap CIs, paired tests, report writer (WP4.4, WP9.2)
- [x] Goodreads loader and eligibility count (WP3.1–3.2 code)
- [x] Privacy tests: owner-only access, deletion cascade, no note text in logs (WP8.3–8.4)
- [x] Locust load test script (WP9.3)
- [x] Labeled synthetic data for smoke runs (last rung of the data ladder)

Still to do (needs data, people or decisions):

- [ ] Download a Goodreads subset, run `count-eligible`, decide at M1 (WP3.1–3.4)
- [ ] License check written down (WP3.3)
- [ ] Measure SBERT embedding speed on our laptops in week 1 (risk R11)
- [ ] Reader interviews and wireframe test with two readers (WP2, risk R8)
- [ ] Real experiment runs with SBERT (WP9.1) and the Turkish hand-built set (risk R10)
- [ ] Load test against the Docker stack, record p95 (O4)
- [ ] Usability test with ≥ 5 participants (WP10, O5)
- [ ] Final report and demo (WP11)
