"""Recompute the paired estimates independently from five joint outcomes per stratum."""

from math import ceil, log, sqrt
from itertools import combinations_with_replacement, product
import numpy as np
from scipy.stats import t, norm

# Excluded/unscored, neither, parameter only, runtime only, both.
# Columns indicate eligibility, parameter focus, runtime focus.
Y = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 0, 1], [1, 1, 1]], dtype=float)
SEED = 20261211


def labels(df):
    valid = (
        df.model.notna()
        & df.behavior_alignment.ge(0.5)
        & df.authors_claim_alignment.ge(0.5)
    )
    return valid.astype(int) * (
        1
        + df.parameter_focus.ge(0.5).astype(int)
        + 2 * df.runtime_focus.ge(0.5).astype(int)
    )


def joint(df):
    cells = []
    for h in ("named_phrase", "other_variant"):
        part = df.loc[df.stratum.eq(h)]
        if len(part) < 2 or not part.n_h.eq(len(part)).all() or part.N_h.nunique() != 1:
            raise ValueError("Invalid stratum counts")
        cells.append(
            (
                int(part.N_h.iloc[0]),
                np.bincount(labels(part), minlength=5),
                int(part.model.isna().sum()),
            )
        )
    return cells


def covariance(cells):
    totals = np.zeros(3)
    blocks = []
    for N, c, _ in cells:
        n = c.sum()
        mu = c @ Y / n
        residual = Y - mu
        blocks.append(N**2 * (1 / n - 1 / N) * (residual.T * c) @ residual / (n - 1))
        totals += N * mu
    return totals, np.array(blocks)


def uncertainty(cells, blocks, gradient):
    v = np.einsum("i,hij,j->h", gradient, blocks, gradient)
    n = np.array([c.sum() for _, c, _ in cells])
    df = v.sum() ** 2 / ((v**2) / (n - 1)).sum()
    return float(np.sqrt(v.sum())), float(df), v


def paired(cells):
    (d, w, r), blocks = covariance(cells)
    gap = (w - r) / d
    se, df, _ = uncertainty(cells, blocks, np.array([-gap, 1, -1]) / d)
    gap_ci = gap + np.array([-1, 1]) * t.ppf(0.975, df) * se
    log_se, log_df, v = uncertainty(cells, blocks, np.array([0, 1 / w, -1 / r]))
    ratio_ci = (w / r) * np.exp(np.array([-1, 1]) * t.ppf(0.975, log_df) * log_se)
    tests = {}
    for k in (1, 2, 3):
        sd, nu, _ = uncertainty(cells, blocks, np.array([0, 1, -k]))
        tests[str(k)] = float(2 * t.sf(abs(w - k * r) / sd, nu))
    return dict(
        parameter_share=w / d,
        runtime_share=r / d,
        gap=gap,
        gap_ci95=gap_ci.tolist(),
        ratio=w / r,
        ratio_ci95=ratio_ci.tolist(),
        contrast_p_two_sided=tests,
        log_variance_by_stratum=v.tolist(),
        other_variant_variance_fraction=v[1] / v.sum(),
    )


def bootstrap(cells, B):
    # Each rescaled mean has covariance (1/n - 1/N) S_h for joint labels.
    rng = np.random.default_rng(SEED)
    totals = np.zeros((B, 3))
    for N, c, _ in cells:
        n = c.sum()
        mean = c @ Y / n
        counts = rng.multinomial(n - 1, c / n, size=B)
        totals += N * (mean + sqrt(1 - n / N) * (counts @ Y / (n - 1) - mean))
    d, w, r = totals.T
    return dict(
        seed=SEED,
        replicates=B,
        gap_percentiles=np.quantile((w - r) / d, [0.025, 0.975]).tolist(),
        ratio_percentiles=np.quantile(w / r, [0.025, 0.975]).tolist(),
    )


def assignments(cell):
    N, c, m = cell
    for changes in combinations_with_replacement(range(5), m):
        new = c + np.bincount(changes, minlength=5)
        new[0] -= m
        yield (N, new, 0)


def quality(df, B=100000):
    cells = joint(df)
    a = paired(cells)
    # This exhaustive check is intended only for the final six or fewer missing IDs.
    if sum(m for _, _, m in cells) > 6:
        raise ValueError("Precision report requires at least 506 scored papers")
    results = [paired(row) for row in product(*(assignments(cell) for cell in cells))]
    a["completion_sensitivity"] = dict(
        joint_count_patterns=len(results),
        min_ratio=min(x["ratio"] for x in results),
        max_ratio=max(x["ratio"] for x in results),
        min_lower_endpoint=min(x["ratio_ci95"][0] for x in results),
        max_parity_p=max(x["contrast_p_two_sided"]["1"] for x in results),
    )
    a["bootstrap"] = bootstrap(cells, B)
    N, counts, m = cells[1]
    a["reversals_to_include_parity"] = None
    for changes in range(1, int(counts[2]) + 1):
        changed = counts.copy()
        changed[2] -= changes
        changed[3] += changes
        check = paired([cells[0], (N, changed, m)])
        if check["ratio_ci95"][0] <= 1:
            a["reversals_to_include_parity"] = changes
            a["reversal_scenario"] = check
            break
    # Illustrative fixed-design precision, holding joint frequencies and
    # the phrase stratum size fixed. No stopping based on observed significance.
    v0, v1 = a["log_variance_by_stratum"]
    N, c, _ = cells[1]
    n = int(c.sum())
    factor = 1.30
    target = (log(factor) / norm.ppf(0.975)) ** 2
    new_n = (
        ceil(1 / ((target - v0) * (1 / n - 1 / N) / v1 + 1 / N))
        if target > v0 and v1 > 0
        else None
    )
    a["planning"] = dict(
        target_multiplicative_half_width=factor,
        other_variant_total=new_n,
        additional_other_variant=max(0, new_n - n) if new_n is not None else None,
    )
    a["joint_counts"] = {
        name: c.tolist()
        for name, (_, c, _) in zip(("named_phrase", "other_variant"), cells)
    }
    return a
