# Risk register

Reviewed every week in WP1 (owner: Celil Korkut). Level = probability × severity on a 3×3 matrix.

| | Minor | Moderate | Major |
|---|---|---|---|
| **Unlikely** | VERY LOW | LOW | MEDIUM |
| **Possible** | LOW | MEDIUM | HIGH |
| **Likely** | MEDIUM | HIGH | VERY HIGH |

| ID | Failure event | P | S | Level | Plan of action | Support in the repo |
|---|---|---|---|---|---|---|
| R1 | Too few eligible users in the real data | Possible | Major | HIGH | Check the data first; Amazon Reviews 2023 before shrinking scope; synthetic last | `aurelia count-eligible`; runner raises "move down the data ladder" |
| R2 | Reviews are a poor stand-in for private notes | Likely | Moderate | HIGH | State the limit; volunteers write short notes in the usability test; word claims carefully | Every report starts with the limitation line |
| R3 | Notes do not improve recommendations | Possible | Moderate | MEDIUM | Report the result either way | Paired tests report p-values and CIs, including nulls |
| R4 | p95 above 2 s with 10 clients | Possible | Moderate | MEDIUM | Precompute embeddings, pgvector index, caching; test early in WP7 | Cached `ItemIndex`, HNSW index, `loadtest/` |
| R5 | Team runs short of time | Likely | Moderate | HIGH | 6–7 h/week; cut order: re-ranking (O3) first, then WP10 survey | Scaffold already covers most code tasks |
| R6 | Data license limits our use | Unlikely | Major | MEDIUM | Use only for experiments; never publish | `data/` is git-ignored |
| R7 | Note text leaks (logs, embeddings, DB) | Unlikely | Major | MEDIUM | No note text in logs, cascade deletion, access control, tests | `tests/test_api.py`, [privacy.md](privacy.md) |
| R8 | Interface too complex | Possible | Moderate | MEDIUM | Three screens; wireframes with two readers in WP2; usability test | `src/aurelia/web/` |
| R9 | Test participants not representative | Possible | Minor | LOW | Mix of ages and backgrounds; report qualitatively with N | [usability-test.md](usability-test.md) |
| R10 | Turkish data too small | Likely | Minor | MEDIUM | Hand-built Turkish set reported separately | `data/turkish/` (local) |
| R11 | Embedding a large subset too slow | Unlikely | Minor | VERY LOW | Measure in week 1; reduce subset if needed | `aurelia embed` prints the model used |

## Log

| Week | Change |
|---|---|
| 0 | Register created from the proposal. |
