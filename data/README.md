# data/

Everything in this folder except this file is git-ignored.

The UCSD Book Graph (Goodreads) data is for **academic use only**: no redistribution, no
commercial use, never publish it (proposal Sections 3.4 and 8, risk R6). Download it yourself
from the UCSD McAuley Lab page and keep it here:

```
data/raw/        the original .json.gz files
data/processed/  output of `aurelia prepare` and `aurelia embed`
```

Data fallback ladder if too few users are eligible (risk R1, milestone M1):

1. UCSD Goodreads (a genre subset first)
2. Amazon Reviews 2023, Books category
3. A smaller scope
4. Labeled synthetic data (`aurelia experiment --synthetic`), last resort only

A small hand-built Turkish set goes in `data/turkish/` and is reported separately (risk R10).
