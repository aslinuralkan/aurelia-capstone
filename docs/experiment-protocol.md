# Cold-start experiment protocol (WP3–WP6, WP9)

Owner: Aslınur Alkan. Code: `src/aurelia/evaluation/`.

## Research question and hypotheses

For users with one to five liked books, do notes written next to books improve recommendations
compared with ratings alone, without reducing diversity or weakening privacy?

* H0: no NDCG@10 gain from notes at 3 seeds. H1: a positive gain.
* Tested with a one-sided Wilcoxon signed-rank test on per-user differences (paired t-test
  reported alongside), effect size Cohen's d_z, and a 95% bootstrap CI of the mean difference.
* **Null results are reported too.**

## Data

* Source: UCSD Book Graph (Goodreads), see [../data/README.md](../data/README.md).
* A rating of 4 or more counts as liked; 0 ("shelved, not rated") rows are dropped.
* Editions and translations are merged into works (`work_id`) by `aurelia prepare`, so a
  reader is never recommended another edition of a book they already liked. One row per
  (user, work): the most recent rating, the earliest date added, and all review texts joined.
  The most-rated edition gives the title and description. `--keep-editions` turns this off.
* The embedded book text is title, author names (from `goodreads_book_authors.json.gz`; main
  authors only, translators and illustrators only when there is no main author), genres and
  description. Without the authors file the author field is left empty rather than filled
  with numeric ids.
* Item embeddings are centred: the catalog mean is subtracted and vectors re-normalised, and
  note embeddings are shifted by the same mean. Without this, works with no description
  (about 22% of the poetry subset) sit close to every profile and fill the content lists.
  Intra-list diversity is measured in the same centred space.
* Review text of seed books stands in for private notes. This is a limitation (risk R2) and is
  printed at the top of every report.

## Eligibility

A user is eligible if they have at least **6 liked books** and at least **5 liked books with
review text** (so every seed can contribute a note). `aurelia count-eligible` prints the counts;
its output is the input to milestone M1 (go / reduce scope).

## Splits

* Eligible users are shuffled with a fixed seed. Half of them (`eval_frac=0.5`, capped by
  `--max-eval-users`) are evaluation users; the rest stay in training.
* Evaluation users are split 20% validation / 80% test.
* **All** rows of evaluation users are removed before building the item-item CF matrix and
  popularity counts. Their seeds still index into the item-item matrix, which needs no row of
  their own. Nothing about a test user's hidden books can leak in.
* Weights α, β, γ, η, ν are tuned by grid search on validation users (H1 with notes, middle
  seed count): first α, β, γ, η with ν = 0, then η and ν together over {0, .25, .5, 1}, so
  "notes off" (η = ν = 0) can win. λ for MMR is the smallest value whose validation NDCG@10 stays within 5% (relative)
  of H1 (objective O3). Test users are never used for tuning.

## Cases

For n ∈ {1, 3, 5} seeds and two strategies:

* `earliest`: the first n liked-with-review books by date added;
* `random`: n random liked-with-review books.

Targets are all the user's other liked books. Seed books are excluded from the ranking. Only
the review text of the seed books becomes notes.

## Design changes after the first full run (logged so they are not hidden)

1. v1 → v2: author names instead of ids in the embedded text, and centred embeddings
   (diagnosis: B1 lists were 62% works without a description).
2. v2 → v3: a separate note term ν in H1/H2 (diagnosis: notes helped B0 significantly but
   not H1, where they only entered through the α-weighted content profile).

v3 is the last change to how notes enter the model. Whatever it shows for O2 is the result.
Outcome of v3 on the poetry subset: validation chose ν = 0 (validation NDCG@10 falls as ν
grows: 0.1535 at ν = 0.1, 0.1482 at ν = 1), so H1 test results equal v2's and O2 is a null
result for the hybrid. Notes do help the popularity baseline (B0+notes − B0 ≈ +0.004,
p ≈ 0.01 at every seed count): they add personal signal where there is none, but add
nothing once collaborative and content signals are present.

## Systems

| ID | Score | With notes |
|---|---|---|
| B0 | log-popularity | + η · cos(item, mean note) |
| B1 | cos(item, profile), profile = unit(Σ liked) | profile += η · unit(Σ notes) |
| B2 | Σ item-item cosine over liked | + η · cos(item, mean note) |
| H1 | α·content + β·collab + γ·genre − δ·negative (each min-max scaled) | via the content profile (η) and a separate term + ν · cos(item, mean note) |
| H2 | MMR over H1's top 100: λ·rel − (1−λ)·max sim to chosen | via H1 |

## Metrics

NDCG@10, Precision@10, Recall@10 per user (binary relevance), intra-list diversity
(1 − mean pairwise cosine) per user, and catalog coverage per system. Means come with 95%
percentile bootstrap CIs over users (1000 resamples).

## Comparisons written to `comparisons.csv`

* O2: each system with notes vs without notes (per seed count, per strategy).
* O1: H1 vs B0 and H1 vs B1, with and without notes.
* O3: H2 vs H1 on NDCG@10 (drop must be ≤ 5% relative) and on intra-list diversity.

## Running

```bash
uv run aurelia count-eligible
AURELIA_EMBEDDER=sbert uv run aurelia embed
AURELIA_EMBEDDER=sbert uv run aurelia experiment --out reports/<name> [--max-eval-users 2000]
```

Outputs: `report.md`, `summary.csv`, `comparisons.csv`, `per_user.csv`, `run.json`
(config, tuned weights, eligibility counts). Keep reports out of git if they contain anything
derived from individual dataset users; aggregated tables are fine to include in the final report.
