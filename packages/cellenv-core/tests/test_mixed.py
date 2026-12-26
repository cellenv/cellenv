"""The random-intercept fit: the algebra against an explicit-matrix fit, and what it says about thin designs."""
from __future__ import annotations

import csv
import math
import random

import pytest

from cellenv import mixed


def rows(spec):
    """spec: (culture, arm, value) triples, as a runs table would hold them."""
    return [{"culture_id": c, "arm": a, "mean_evoked_spikes_per_trial": v, "state": "COMPLETED", "div_days": 20.0}
            for c, a, v in spec]


# ---------- the algebra ----------

def _explicit(xs, ys, lam):
    """The same GLS, with the whole covariance matrix written out: beta, log|W| and the residual form."""
    n = len(ys)
    w = [[(1.0 + lam if i == j else lam) if g_i == g_j else 0.0
          for j, (g_j, _) in enumerate(xs)] for i, (g_i, _) in enumerate(xs)]
    winv = mixed._inverse(w)
    design = [row for _, row in xs]
    p = len(design[0])
    a = [[sum(design[i][j] * winv[i][k] * design[k][c] for i in range(n) for k in range(n)) for c in range(p)]
         for j in range(p)]
    b = [sum(design[i][j] * winv[i][k] * ys[k] for i in range(n) for k in range(n)) for j in range(p)]
    beta, _ = mixed._solve(a, b)
    yy = sum(ys[i] * winv[i][k] * ys[k] for i in range(n) for k in range(n))
    _, logdet_w = mixed._solve(w, [0.0] * n)[0], mixed._solve(w, [1.0] + [0.0] * (n - 1))[1]
    return beta, yy - sum(b[j] * beta[j] for j in range(p)), logdet_w



def _coded(fit, code: str) -> bool:
    """Every note carries a code, so a console can translate it without matching on the English."""
    return any(n["code"] == code and n["text"] for n in fit.notes)


def test_grouped_algebra_matches_the_explicit_matrix():
    rnd = random.Random(7)
    xs, ys, groups = [], [], {}
    for g in ("A", "B", "C"):
        for _ in range(rnd.randint(2, 4)):
            row = [1.0, float(rnd.randint(0, 1)), rnd.uniform(10, 30)]
            xs.append((g, row))
            ys.append(rnd.uniform(0, 5))
            gx, gy = groups.setdefault(g, ([], []))
            gx.append(row)
            gy.append(ys[-1])
    for lam in (0.0, 0.3, 2.5, 40.0):
        beta, inv, rss, logdet_w, _, n = mixed._profile(list(groups.values()), lam, 3)
        beta_ref, rss_ref, logdet_ref = _explicit(xs, ys, lam)
        assert n == len(ys)
        assert logdet_w == pytest.approx(logdet_ref, rel=1e-9)
        assert rss == pytest.approx(rss_ref, rel=1e-9)
        for got, want in zip(beta, beta_ref, strict=True):
            assert got == pytest.approx(want, rel=1e-9, abs=1e-9)
        assert inv[0][0] > 0


def test_t_distribution_against_known_values():
    assert mixed.t_sf(2.0, 10) == pytest.approx(0.073388, rel=1e-5)
    assert mixed.t_sf(2.228139, 10) == pytest.approx(0.05, rel=1e-5)
    assert mixed.t_sf(0.0, 5) == pytest.approx(1.0, rel=1e-9)
    assert mixed.t_quantile(0.05, 10) == pytest.approx(2.228139, rel=1e-5)
    assert mixed.t_quantile(0.05, 30) == pytest.approx(2.042272, rel=1e-5)


def test_recovers_an_effect_and_the_culture_spread():
    rnd = random.Random(3)
    spec = []
    for i, offset in enumerate((-2.0, 0.0, 2.0, 4.0)):          # four cultures, far apart
        for arm, effect in (("control", 0.0), ("long_rest", 1.5)):
            for _ in range(4):
                spec.append((f"cul{i}", arm, 10.0 + offset + effect + rnd.gauss(0, 0.2)))
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert fit.reference == "control"
    assert fit.n == 32 and fit.groups == 4
    diff = fit.contrasts[0]
    assert diff.name == "long_rest - control"
    assert diff.estimate == pytest.approx(1.5, abs=0.2)
    assert diff.ci_low < 1.5 < diff.ci_high
    assert diff.p < 1e-6
    assert fit.sigma_u > 1.0 > fit.sigma_e          # cultures differ far more than runs of one culture
    assert fit.icc > 0.9
    assert diff.basis == "within"                   # both arms were run on every culture
    assert fit.notes == []


def test_arms_split_across_cultures_are_judged_by_cultures_not_by_runs():
    """Four cultures, two an arm, four tight runs each: a naive comparison of 16 runs would be far surer."""
    spec = []
    for culture, arm, offset in (("cul0", "control", -3.0), ("cul1", "control", 3.0),
                                 ("cul2", "long_rest", -2.6), ("cul3", "long_rest", 3.6)):
        for k in range(4):
            spec.append((culture, arm, 10.0 + offset + 0.02 * k))
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    diff = fit.contrasts[0]
    per_arm = {a: [v for _, arm, v in spec if arm == a] for a in ("control", "long_rest")}
    naive_sd = math.sqrt(sum(sum((v - sum(vs) / len(vs)) ** 2 for v in vs) for vs in per_arm.values())
                         / (len(spec) - 2))
    naive_se = naive_sd * math.sqrt(2 / 8)
    assert diff.basis == "between"
    assert diff.df == pytest.approx(2.0)              # four cultures, two between terms
    assert diff.se > naive_se                          # the culture spread is where the uncertainty lives
    assert diff.ci_low < 0.0 < diff.ci_high            # two cultures an arm cannot settle a 0.3 difference
    assert fit.icc > 0.9


def test_runs_with_no_spread_keep_the_estimates_and_drop_the_intervals():
    """What a deterministic simulator gives: the same number twice. The difference is real, its p-value is not."""
    spec = [("cul0", "control", 10.0), ("cul0", "control", 10.0),
            ("cul0", "long_rest", 12.5), ("cul0", "long_rest", 12.5)]
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert _coded(fit, "no_spread")
    diff = fit.contrasts[0]
    assert diff.estimate == pytest.approx(2.5, abs=0.3)
    assert diff.p is None and diff.ci_low is None and diff.ci_high is None
    assert fit.means["control"][1] is None
    assert "–" in mixed.report(fit)
    assert "NaN" not in mixed.to_json(fit) and "Infinity" not in mixed.to_json(fit)
    assert fit.loglik_reml is None


def test_an_arm_that_sits_on_its_own_culture_is_called_out():
    spec = [("cul0", "control", 10.0), ("cul0", "control", 10.2), ("cul0", "control", 9.8),
            ("cul1", "long_rest", 12.0), ("cul1", "long_rest", 12.2), ("cul1", "long_rest", 11.8)]
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert _coded(fit, "arms_confounded")
    assert fit.contrasts[0].basis == "between"
    assert fit.contrasts[0].df == pytest.approx(0.0)        # two cultures, two between terms: nothing left


def test_one_run_in_an_arm_is_named_and_one_culture_is_a_note_not_a_crash():
    spec = [("cul0", "control", 10.0), ("cul0", "control", 10.4), ("cul0", "control", 10.2),
            ("cul0", "long_rest", 12.0), ("cul0", "long_rest", 11.6), ("cul0", "soft", 11.0)]
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert any(n["code"] == "single_run_arm" and "soft" in n["text"] for n in fit.notes)
    assert _coded(fit, "one_group")
    assert any("about that culture only" in n["text"] for n in fit.notes)   # not "the difference holds"
    # With one culture there is no second level to put a spread on, so it is not estimated rather than 0.
    assert fit.groups == 1 and fit.group_term is False and fit.icc is None and fit.sigma_u is None
    text = mixed.report(fit)
    assert "(1|culture_id)" not in text and "between culture_ids not estimated" in text
    assert fit.levels == ["control", "long_rest", "soft"]
    # Every arm's mean carries the intercept, so with one culture no arm gets an interval -- not just some.
    assert all(fit.means[lvl][1] is None and fit.means[lvl][2] is None for lvl in fit.levels)
    assert {c.basis for c in fit.coefficients[1:]} == {"within"}       # the differences still have theirs


def test_runs_without_a_culture_are_not_called_one_culture():
    """A local run records no culture and the lake writes `unassigned`: that is missing, not shared."""
    spec = [("unassigned", "a", 10.0), ("unassigned", "a", 10.6), ("unassigned", "b", 12.0),
            ("unassigned", "b", 12.4)]
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert _coded(fit, "no_group_recorded") and not _coded(fit, "one_group")
    assert fit.groups_recorded is False and fit.n == 4
    assert fit.group_term is False and fit.sigma_u is None and fit.icc is None
    assert "4 runs, no culture_id recorded" in mixed.report(fit)
    assert fit.contrasts[0].estimate == pytest.approx(1.9, abs=0.2)


def test_runs_without_a_culture_are_left_out_when_others_have_one():
    """They cannot be put beside the labelled runs, and together they are not one culture either."""
    spec = [("unassigned", "a", 10.0), ("unassigned", "a", 10.6), ("unassigned", "b", 12.0),
            ("unassigned", "b", 12.4),
            ("cul1", "a", 14.0), ("cul1", "b", 16.2), ("cul2", "a", 14.4), ("cul2", "b", 16.0)]
    fit = mixed.fit_random_intercept(rows(spec), "mean_evoked_spikes_per_trial")
    assert fit.n == 4 and fit.dropped == 4 and fit.groups == 2 and fit.groups_recorded is True
    assert fit.group_term is True and fit.sigma_u is not None and fit.icc is not None
    assert any(n["code"] == "unrecorded_runs_dropped" and "4 run(s)" in n["text"] for n in fit.notes)
    assert "4 left out" in mixed.report(fit)          # the count reaches the summary line, not only the notes
    assert not _coded(fit, "one_group") and not _coded(fit, "no_group_recorded")
    assert fit.runs_per_group == {"cul1": 2, "cul2": 2}


def test_covariate_and_reference_choice():
    rnd = random.Random(11)
    spec, divs = [], {}
    for i in range(4):
        for arm in ("a", "b"):
            for k in range(3):
                div = 14.0 + 3 * k
                spec.append((f"cul{i}", arm, 8.0 + 0.1 * div + (0.5 if arm == "b" else 0.0) + rnd.gauss(0, 0.1)))
                divs[len(spec) - 1] = div
    table = rows(spec)
    for i, r in enumerate(table):
        r["div_days"] = divs[i]
    fit = mixed.fit_random_intercept(table, "mean_evoked_spikes_per_trial", covariates=["div_days"], reference="b")
    assert fit.reference == "b" and fit.contrasts[0].name == "a - b"
    assert fit.contrasts[0].estimate == pytest.approx(-0.5, abs=0.15)
    names = [c.name for c in fit.coefficients]
    assert names == ["intercept", "arm[a]", "div_days"]
    assert dict(zip(names, (c.estimate for c in fit.coefficients), strict=True))["div_days"] == pytest.approx(0.1, abs=0.03)


def test_refusals():
    with pytest.raises(mixed.AnalysisError, match="nothing to compare"):
        mixed.fit_random_intercept(rows([("c", "a", 1.0), ("c", "a", 2.0), ("c", "a", 3.0), ("c", "a", 4.0)]),
                                   "mean_evoked_spikes_per_trial")
    with pytest.raises(mixed.AnalysisError, match="all filled in"):
        mixed.fit_random_intercept(rows([("c", "a", 1.0)]), "nope")
    with pytest.raises(mixed.AnalysisError, match="not one of"):
        mixed.fit_random_intercept(rows([("c", "a", 1.0), ("c", "b", 2.0), ("c", "b", 3.0), ("c", "a", 4.0)]),
                                   "mean_evoked_spikes_per_trial", reference="control")
    with pytest.raises(mixed.AnalysisError, match="too few"):
        mixed.fit_random_intercept(rows([("c", "a", 1.0), ("c", "b", 2.0)]), "mean_evoked_spikes_per_trial")


# ---------- reading a lake ----------

def _write_csv(path, table):
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)


def test_analyze_lake_reads_csv_and_keeps_one_study(tmp_path):
    table = rows([("cul0", "control", 10.0), ("cul0", "long_rest", 11.0), ("cul1", "control", 13.0),
                  ("cul1", "long_rest", 14.2), ("cul0", "control", 10.4), ("cul1", "long_rest", 14.0)])
    for r in table:
        r["study_id"] = "st_1"
    other = rows([("cul9", "control", 99.0)])
    for r in other:
        r["study_id"] = "st_2"
    failed = rows([("cul0", "long_rest", 0.0)])
    failed[0].update(state="FAILED", study_id="st_1")
    _write_csv(tmp_path / "runs.csv", table + other + failed)

    fit = mixed.analyze_lake(tmp_path, study="st_1")
    assert fit.n == 6 and fit.groups == 2 and fit.dropped == 1
    assert _coded(fit, "runs_unfinished")
    assert fit.contrasts[0].name == "long_rest - control"
    text = mixed.report(fit)
    assert "mean_evoked_spikes_per_trial ~ arm + (1|culture_id)" in text
    assert "long_rest" in text and "95% CI" in text
    assert fit.as_dict()["spec"] == mixed.SPEC
    assert '"spec": "cellenv-mixed/1"' in mixed.to_json(fit)

    with pytest.raises(mixed.AnalysisError, match="no run of study"):
        mixed.analyze_lake(tmp_path, study="st_404")
    (tmp_path / "empty").mkdir()
    with pytest.raises(mixed.AnalysisError, match=r"no runs\.parquet or runs\.csv"):
        mixed.analyze_lake(tmp_path / "empty")


def test_analyze_lake_reads_the_parquet_table(tmp_path):
    pq = pytest.importorskip("pyarrow.parquet")
    pa = pytest.importorskip("pyarrow")
    table = rows([("cul0", "control", 10.0), ("cul0", "long_rest", 11.0), ("cul1", "control", 13.0),
                  ("cul1", "long_rest", 14.2), ("cul0", "control", 10.4), ("cul1", "long_rest", 14.0)])
    pq.write_table(pa.table({k: [r[k] for r in table] for k in table[0]}), tmp_path / "runs.parquet")
    fit = mixed.analyze_lake(tmp_path)
    assert fit.n == 6
    assert fit.contrasts[0].estimate == pytest.approx(0.95, abs=0.3)
