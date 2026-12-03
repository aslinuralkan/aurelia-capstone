"""95% bootstrap confidence intervals and paired tests (proposal Section 7.3)."""

from collections.abc import Sequence

import numpy as np
from scipy import stats


def bootstrap_ci(
    values: Sequence[float], n_boot: int = 1000, alpha: float = 0.05, seed: int = 0
) -> tuple[float, float, float]:
    """Return (mean, lower, upper) using the percentile bootstrap over users."""
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, x.size, size=(n_boot, x.size))].mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return float(x.mean()), float(lo), float(hi)


def paired_comparison(
    a: Sequence[float], b: Sequence[float], n_boot: int = 1000, seed: int = 0
) -> dict[str, float]:
    """Compare per-user scores of system A (e.g. with notes) against B (without).

    H0: no difference. Reports the mean difference A - B with a bootstrap CI, the one-sided
    Wilcoxon signed-rank p-value (H1: A > B), a paired t-test p-value and Cohen's d_z.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired samples must have the same length")
    d = a - b
    mean, lo, hi = bootstrap_ci(d, n_boot=n_boot, seed=seed)
    sd = d.std(ddof=1) if d.size > 1 else 0.0
    if d.size == 0 or np.allclose(d, 0):
        w_p = t_p = 1.0
    else:
        w_p = float(stats.wilcoxon(a, b, alternative="greater", zero_method="zsplit").pvalue)
        t_p = (
            float(stats.ttest_rel(a, b, alternative="greater").pvalue)
            if sd > 0
            else (0.0 if mean > 0 else 1.0)
        )
    return {
        "n": int(d.size),
        "mean_diff": mean,
        "ci_low": lo,
        "ci_high": hi,
        "wilcoxon_p": w_p,
        "ttest_p": t_p,
        "cohens_dz": float(mean / sd) if sd > 0 else 0.0,
    }
