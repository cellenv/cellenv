"""A random-intercept model over the lake tables, for a study that spans cultures (Part B).

A study's runs are not independent observations. Several runs sit on the same culture, and cultures
differ from each other more than two runs of one culture do. Averaging the runs of an arm and comparing
the averages treats every run as if it were a new culture, which makes the difference between arms look
better determined than it is -- the usual way a screening result fails to repeat.

So the comparison here is a linear model with one random intercept per culture:

    y_ij = x_ij' beta + u_i + e_ij,    u_i ~ N(0, sigma_u^2),  e_ij ~ N(0, sigma_e^2)

fitted by REML -- the variance ratio by a one-dimensional search, the fixed effects by generalised least
squares at that ratio, both in closed form per culture, so the fit needs nothing but the standard library.
Degrees of freedom are between-within: an effect that is constant inside every culture (an arm assigned
per culture) is counted against the number of cultures, not the number of runs, because that is what it
can be told apart by.

This is a screening tool. It reports what it fitted, how thin the design was, and refuses rather than
guesses when a term cannot be separated; it is not a substitute for the analysis a paper needs.
"""
from __future__ import annotations

import csv
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

SPEC = "cellenv-mixed/1"
REFERENCE_NAMES = ("control", "sham", "baseline")      # tried in order when no reference is given
# What a run that recorded no culture carries in the lake, which is not a culture every such run shares.
UNRECORDED_GROUPS = ("unassigned", "unknown", "-")


class AnalysisError(ValueError):
    """The model cannot be fitted as asked."""


@dataclass
class Effect:
    """One estimate with its uncertainty, in the response's own units.

    `t`, `p` and the interval are null where they are not defined: no degrees of freedom left, or runs that
    recorded the very same number, which leaves no spread to judge the estimate against."""
    name: str
    estimate: float
    se: float
    df: float
    t: float | None
    p: float | None
    ci_low: float | None
    ci_high: float | None
    basis: str = "within"                               # which degrees of freedom it was judged against


@dataclass
class Fit:
    spec: str
    response: str
    group: str
    fixed: str
    covariates: list[str]
    reference: str
    levels: list[str]
    n: int
    groups: int
    groups_recorded: bool          # false where no run said which group it was on, so `groups` is a stand-in
    group_term: bool               # false where the fit had no group term, so there is no group spread to give
    runs_per_group: dict[str, int]
    runs_per_level: dict[str, int]
    sigma_u: float | None          # null where the fit had no group term: it was not estimated, it is not zero
    sigma_e: float
    icc: float | None
    loglik_reml: float | None      # undefined where the runs left no spread at all
    coefficients: list[Effect]
    means: dict[str, list[float | None]]                # level -> [estimate, ci_low, ci_high]
    contrasts: list[Effect]
    dropped: int = 0
    # Each note is {"code", "text", "values"}: the text is English for the CLI and the JSON, the code and
    # the values let a console say the same thing in its own language without matching on the wording.
    notes: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


# ---------- small linear algebra (p is the number of fixed effects: a handful) ----------

def _solve(a: list[list[float]], b: list[float]) -> tuple[list[float], float]:
    """Solution of a x = b and log|a|, by Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    logdet = 0.0
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            raise AnalysisError("the fixed effects cannot be separated: two of them say the same thing")
        if pivot != col:
            m[col], m[pivot] = m[pivot], m[col]
        logdet += math.log(abs(m[col][col]))
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in reversed(range(n)):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x, logdet          # |a| > 0 here: a is X'W^-1X, so the sign of the pivots is of no interest


def _inverse(a: list[list[float]]) -> list[list[float]]:
    n = len(a)
    cols = []
    for i in range(n):
        e = [1.0 if j == i else 0.0 for j in range(n)]
        cols.append(_solve(a, e)[0])
    return [[cols[j][i] for j in range(n)] for i in range(n)]


# ---------- t distribution, by the regularised incomplete beta ----------

def _betacf(a: float, b: float, x: float) -> float:
    tiny, c, d = 1e-30, 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (tiny if abs(d) < tiny else d)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for num in (m * (b - m) * x / ((a + m2 - 1.0) * (a + m2)),
                    -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1.0))):
            d = 1.0 + num * d
            c = 1.0 + num / (tiny if abs(c) < tiny else c)
            d = 1.0 / (tiny if abs(d) < tiny else d)
            h *= d * c
        if abs(d * c - 1.0) < 1e-12:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                          + b * math.log1p(-x) + a * math.log(x)) * _betacf(b, a, 1.0 - x) / b


def t_sf(t: float, df: float) -> float:
    """Two-sided tail of Student's t: the p-value of an estimate t standard errors from zero."""
    if df <= 0 or not math.isfinite(t):
        return float("nan")
    return _betainc(df / 2.0, 0.5, df / (df + t * t))


def t_quantile(p: float, df: float) -> float:
    """The t value with two-sided tail p, by bisection on t_sf (p = 0.05 gives the 95% multiplier)."""
    if df <= 0:
        return float("nan")
    lo, hi = 0.0, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_sf(mid, df) > p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ---------- the fit ----------

def _number(v: Any) -> float | None:
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _profile(groups: list[tuple[list[list[float]], list[float]]], lam: float, p: int) -> tuple:
    """GLS at variance ratio `lam`: (beta, A inverse, residual quadratic form, log|W|, log|A|, n)."""
    a = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    yy, logdet_w, n = 0.0, 0.0, 0
    for xs, ys in groups:
        ni = len(ys)
        n += ni
        c = lam / (1.0 + lam * ni)
        logdet_w += math.log1p(lam * ni)
        sx = [sum(row[j] for row in xs) for j in range(p)]
        sy = sum(ys)
        for j in range(p):
            for k in range(p):
                a[j][k] += sum(row[j] * row[k] for row in xs) - c * sx[j] * sx[k]
            b[j] += sum(row[j] * y for row, y in zip(xs, ys, strict=True)) - c * sx[j] * sy
        yy += sum(y * y for y in ys) - c * sy * sy
    beta, logdet_a = _solve(a, b)
    rss = yy - sum(b[j] * beta[j] for j in range(p))
    return beta, _inverse(a), max(rss, 1e-300), logdet_w, logdet_a, n


def _reml(groups, lam: float, p: int) -> float:
    _, _, rss, logdet_w, logdet_a, n = _profile(groups, lam, p)
    k = n - p
    return -0.5 * (logdet_w + logdet_a + k * math.log(rss / k) + k)


def fit_random_intercept(rows: Sequence[dict], response: str, group: str = "culture_id", fixed: str = "arm",
                         covariates: Sequence[str] = (), reference: str | None = None) -> Fit:
    """Fit `response ~ fixed + covariates + (1|group)` by REML over the rows of a lake `runs` table."""
    covariates = list(covariates)
    kept, dropped = [], 0
    for r in rows:
        y = _number(r.get(response))
        g, lvl = r.get(group), r.get(fixed)
        cov = [_number(r.get(c)) for c in covariates]
        if y is None or not g or not lvl or any(c is None for c in cov):
            dropped += 1
            continue
        kept.append((str(g), str(lvl), y, [float(c) for c in cov]))
    if not kept:
        raise AnalysisError(f"no row has {response}, {group} and {fixed} all filled in")
    unrecorded = [r for r in kept if r[0].lower() in UNRECORDED_GROUPS]
    nameless = len(unrecorded) if len(unrecorded) < len(kept) else 0
    if nameless:
        # A run that did not record its culture cannot be placed in the hierarchy. Counting them together
        # would claim they share a culture, and counting each on its own would claim they are independent,
        # so they are left out and said to be left out.
        kept = [r for r in kept if r[0].lower() not in UNRECORDED_GROUPS]
        dropped += nameless
    levels = sorted({lvl for _, lvl, _, _ in kept})
    if len(levels) < 2:
        raise AnalysisError(f"{fixed} has one value ({levels[0]}): there is nothing to compare")
    if reference is None:
        reference = next((n for n in REFERENCE_NAMES if n in levels), levels[0])
    elif reference not in levels:
        raise AnalysisError(f"{reference!r} is not one of the {fixed} values: {', '.join(levels)}")
    others = [l for l in levels if l != reference]
    names = ["intercept"] + [f"{fixed}[{l}]" for l in others] + list(covariates)
    p = len(names)

    by_group: dict[str, tuple[list[list[float]], list[float]]] = {}
    for g, lvl, y, cov in kept:
        xs, ys = by_group.setdefault(g, ([], []))
        xs.append([1.0] + [1.0 if lvl == o else 0.0 for o in others] + cov)
        ys.append(y)
    groups = list(by_group.values())
    n, ngroups = len(kept), len(groups)
    if n - p < 2:
        raise AnalysisError(f"{n} usable runs for {p} terms: too few to estimate the spread")

    notes: list[dict] = []

    def note(code: str, text: str, **values: str) -> None:
        notes.append({"code": code, "text": text, "values": values})

    if nameless:
        note("unrecorded_runs_dropped",
             f"{nameless} run(s) recorded no {group} and were left out: a run that does not say which "
             f"culture it was on cannot be placed beside the ones that do", runs=str(nameless))
    best, span = 0.0, None
    nameless_only = all(g.lower() in UNRECORDED_GROUPS for g in by_group)
    if ngroups < 2:
        only = next(iter(by_group))
        # One culture cannot confound the arms -- there is nothing for the difference to be confounded with.
        # What this study cannot say is whether the same difference would appear on another culture.
        if only.lower() not in UNRECORDED_GROUPS:
            note("one_group",
                 f"every run is on one {group}: this result is about that culture only, and this study cannot "
                 f"say whether others would show the same")
        else:
            note("no_group_recorded",
                 f"no run recorded which {group} it ran on, so the fit has no {group} term and a difference "
                 f"between {fixed} values cannot be told from a difference between cultures")
    else:
        lo, hi = -9.0, 9.0                               # log of the variance ratio
        phi = (math.sqrt(5.0) - 1.0) / 2.0
        a, b = lo, hi
        c_, d_ = b - phi * (b - a), a + phi * (b - a)
        fc, fd = _reml(groups, math.exp(c_), p), _reml(groups, math.exp(d_), p)
        for _ in range(60):
            if fc > fd:
                b, d_, fd = d_, c_, fc
                c_ = b - phi * (b - a)
                fc = _reml(groups, math.exp(c_), p)
            else:
                a, c_, fc = c_, d_, fd
                d_ = a + phi * (b - a)
                fd = _reml(groups, math.exp(d_), p)
        inner = math.exp((a + b) / 2.0)
        best = inner if _reml(groups, inner, p) > _reml(groups, 0.0, p) else 0.0
        span = (lo, hi)
    if span and best > 0 and abs(math.log(best) - span[1]) < 0.2:
        note("group_spread_at_edge",
             f"the {group} spread ran to the edge of the search: read the ratio as 'large', not as a number")

    beta, inv, rss, logdet_w, logdet_a, _ = _profile(groups, best, p)
    k = n - p
    sigma2_e = rss / k
    scale = max(abs(sum(y for _, _, y, _ in kept) / n), 1.0)
    if sigma2_e < (1e-9 * scale) ** 2:                   # a deterministic simulator gives runs with no spread
        sigma2_e = 0.0
        note("no_spread",
             f"the runs of an arm recorded the same {response} exactly, so there is no spread to judge "
             f"a difference against: the estimates stand, the intervals and p-values were not computed")
    loglik = -0.5 * (logdet_w + logdet_a + k * math.log(sigma2_e) + k) if sigma2_e > 0 else None

    # between-within degrees of freedom: a column that never varies inside a group is judged by cultures
    between = []
    for j in range(p):
        varies = any(len({row[j] for row in xs}) > 1 for xs, _ in groups)
        between.append(not varies)
    n_between = sum(between)
    df_between = max(ngroups - n_between, 0)
    df_within = max(n - ngroups - (p - n_between), 0)

    runs_per_level = {l: sum(1 for _, lvl, _, _ in kept if lvl == l) for l in levels}
    thin = [l for l, c in runs_per_level.items() if c < 2]
    if thin:
        note("single_run_arm", f"{', '.join(thin)} has a single run: its estimate rests on one measurement",
             arms=", ".join(thin))
    if ngroups >= 2:
        per_level_groups = {l: {g for g, lvl, _, _ in kept if lvl == l} for l in levels}
        if all(len(s) == 1 for s in per_level_groups.values()) and len({next(iter(s)) for s in per_level_groups.values()}) == len(levels):
            note("arms_confounded",
                 f"each {fixed} value sits on its own {group}: the two cannot be told apart, whatever "
                 f"the estimate says")

    def effect(name: str, est: float, var: float, basis: str) -> Effect:
        df = df_between if basis == "between" else df_within
        se = math.sqrt(max(var, 0.0))
        if se <= 0 or df <= 0:                           # nothing to judge the estimate against
            return Effect(name=name, estimate=est, se=se, df=float(df), t=None, p=None,
                          ci_low=None, ci_high=None, basis=basis)
        t = est / se
        half = t_quantile(0.05, df) * se
        return Effect(name=name, estimate=est, se=se, df=float(df), t=t, p=t_sf(t, df),
                      ci_low=est - half, ci_high=est + half, basis=basis)

    coefficients = [effect(names[j], beta[j], sigma2_e * inv[j][j], "between" if between[j] else "within")
                    for j in range(p)]
    contrasts = [replace(coefficients[1 + i], name=f"{l} - {reference}") for i, l in enumerate(others)]

    means: dict[str, list[float]] = {}
    cov_mean = [sum(c[i] for _, _, _, c in kept) / n for i in range(len(covariates))]
    for lvl in levels:
        x = [1.0] + [1.0 if lvl == o else 0.0 for o in others] + cov_mean
        est = sum(x[j] * beta[j] for j in range(p))
        var = sigma2_e * sum(x[j] * inv[j][k] * x[k] for j in range(p) for k in range(p))
        # An arm's mean carries the intercept, which is a between-culture quantity whichever arm it is, so
        # every arm is judged the same way. Judging only the reference arm that way would leave one arm
        # without an interval while its neighbour, estimated from as many runs, had one.
        e = effect(lvl, est, var, "between")
        means[lvl] = [e.estimate, e.ci_low, e.ci_high]

    sigma_e = math.sqrt(sigma2_e)
    # With one group (or none recorded) there is no second level to put a spread on: reporting 0 would read
    # as "the cultures did not differ", which is a finding this study cannot make. It is left undefined.
    group_term = ngroups > 1
    sigma_u = math.sqrt(best * sigma2_e) if group_term else None
    return Fit(spec=SPEC, response=response, group=group, fixed=fixed, covariates=covariates,
               reference=reference, levels=levels, n=n, groups=ngroups, groups_recorded=not nameless_only,
               group_term=group_term,
               runs_per_group={g: len(ys) for g, (_, ys) in by_group.items()},
               runs_per_level=runs_per_level, sigma_u=sigma_u, sigma_e=sigma_e,
               icc=best / (1.0 + best) if group_term else None, loglik_reml=loglik, coefficients=coefficients,
               means=means, contrasts=contrasts, dropped=dropped, notes=notes)


# ---------- reading a lake ----------

def read_runs(path: str | Path) -> list[dict]:
    """The `runs` table of a lake export, as rows: a folder, or the table file itself."""
    p = Path(path)
    if p.is_dir():
        for name in ("runs.parquet", "runs.csv"):
            if (p / name).exists():
                p = p / name
                break
        else:
            raise AnalysisError(f"{path} holds no runs.parquet or runs.csv: export it with `cellenv lake`")
    if p.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError:
            raise AnalysisError("reading Parquet needs pyarrow: pip install 'cellenv[lake]', "
                                "or export the table as CSV with `cellenv lake --format csv`") from None
        return pq.read_table(p).to_pylist()
    if not p.exists():
        raise AnalysisError(f"{p} is not there")
    with p.open(newline="") as fh:
        return list(csv.DictReader(fh))


def analyze_lake(path: str | Path, response: str = "mean_evoked_spikes_per_trial", group: str = "culture_id",
                 fixed: str = "arm", covariates: Sequence[str] = (), reference: str | None = None,
                 study: str | None = None) -> Fit:
    """Fit one lake export. `study` keeps only that study's runs, for a lake holding several."""
    rows = read_runs(path)
    if study:
        rows = [r for r in rows if r.get("study_id") == study]
        if not rows:
            raise AnalysisError(f"no run of study {study} in {path}")
    completed = [r for r in rows if not r.get("state") or str(r["state"]).upper() == "COMPLETED"]
    fit = fit_random_intercept(completed, response, group=group, fixed=fixed, covariates=covariates,
                               reference=reference)
    fit.dropped += len(rows) - len(completed)
    if len(rows) != len(completed):
        fit.notes.append({"code": "runs_unfinished",
                          "text": f"{len(rows) - len(completed)} run(s) that did not finish were left out",
                          "values": {"runs": str(len(rows) - len(completed))}})
    return fit


def _interval(lo: float | None, hi: float | None) -> str:
    return f"[{lo:.4g}, {hi:.4g}]" if lo is not None and hi is not None else "–"


def report(fit: Fit) -> str:
    """The fit as the lines a person reads: what was fitted, each arm, each difference, then the caveats."""
    out = [f"{fit.response} ~ {fit.fixed}"
           + (" + " + " + ".join(fit.covariates) if fit.covariates else "")
           + (f" + (1|{fit.group})" if fit.group_term else ""),
           (f"  {fit.n} runs on {fit.groups} {fit.group}{'' if fit.groups == 1 else 's'}, "
            f"reference {fit.reference}" if fit.groups_recorded
            else f"  {fit.n} runs, no {fit.group} recorded, reference {fit.reference}")
           + (f", {fit.dropped} left out" if fit.dropped else ""),
           (f"  spread  between {fit.group}s {fit.sigma_u:.4g}   within {fit.sigma_e:.4g}   "
            f"ICC {fit.icc:.3f}" if fit.group_term else
            f"  spread  between {fit.group}s not estimated   within {fit.sigma_e:.4g}   ICC not estimated"),
           f"  {'arm':<16}{'runs':>5}{'estimate':>12}{'95% CI':>26}"]
    for lvl in fit.levels:
        est, lo, hi = fit.means[lvl]
        out.append(f"  {lvl:<16}{fit.runs_per_level[lvl]:>5}{est:>12.4g}{_interval(lo, hi):>26}")
    # A difference's name is two arm names joined, so it needs a wider column than an arm's own name.
    width = max(20, *(len(c.name) + 2 for c in fit.contrasts))
    out.append(f"  {'difference':<{width}}{'df':>5}{'estimate':>12}{'95% CI':>26}{'p':>10}")
    for c in fit.contrasts:
        out.append(f"  {c.name:<{width}}{c.df:>5.0f}{c.estimate:>12.4g}{_interval(c.ci_low, c.ci_high):>26}"
                   + (f"{c.p:>10.4f}" if c.p is not None else f"{'–':>10}")) 
    out += [f"  note: {n['text']}" for n in fit.notes]
    return "\n".join(out)


def to_json(fit: Fit) -> str:
    return json.dumps(fit.as_dict(), indent=1)
