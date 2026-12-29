import importlib
from itertools import combinations

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

import lib

build = importlib.import_module("01_build")


def frame(rows):
    cols = build.USE
    d = pd.DataFrame(rows).reindex(columns=cols)
    for c in build.ATT + build.BEST + ["Age", "BodyweightKg", "TotalKg"]:
        d[c] = d[c].astype(float)
    return d


def meet(date, best, **kw):
    return {"Name": "a", "Equipment": "Raw", "Sex": "M", "Event": "SBD", "Sanctioned": "Yes", "Place": "1",
            "Date": date, "MeetName": "m", "Federation": "F", "Squat1Kg": best, "Best3SquatKg": best, **kw}


def history_of(rows):
    d = frame(rows)
    d["Date"] = pd.to_datetime(d.Date).astype("datetime64[ns]")
    return build.history(d, 730)


def test_same_day_and_future_never_enter_the_best():
    h = history_of([meet("2020-01-01", 100), meet("2020-06-01", 150, MeetName="x"),
                    meet("2020-06-01", 180, MeetName="y"), meet("2021-01-01", 200)])
    assert np.isnan(h.pb0[0])
    assert h.pb0[1] == 100 and h.pb0[2] == 100  # the other meet on the same day is not used
    assert h.pb0[3] == 180 and h.n_prior[3] == 3 and h.gap[3] == 214 and h.pbage0[3] == 214


def test_window_is_730_days():
    h = history_of([meet("2018-01-01", 300), meet("2019-01-01", 100), meet("2020-06-01", 120)])
    assert h.pb0[2] == 100 and h.n_prior[2] == 1


def test_dq_stays_and_duplicates_go():
    rows = [meet("2020-01-01", 100, Place="DQ"), meet("2020-01-01", 100, Place="DQ"),
            meet("2020-02-01", 100, Place="NS"), meet("2020-03-01", 100, Place="G")]
    out, _ = build.clean_rows(frame(rows))
    assert sorted(out.Place) == ["DQ", "G"]


def test_two_failures_likelihood_matches_enumeration():
    X = np.random.default_rng(1).normal(size=(3, 4))
    b = np.array([0.7, -0.3, 0.2, 1.1])
    bomb = np.array([1.0, 0.0, 1.0])
    S = lib.clogit_sets(np.zeros(3), np.arange(3), bomb, X)
    eta = X @ b
    pairs = list(combinations(range(3), 2))
    full = np.exp(eta[0] + eta[2]) / sum(np.exp(eta[i] + eta[j]) for i, j in pairs)
    assert lib.clogit_probs(S, b)[0, S["odd"][0]] == pytest.approx(full)


def test_newton_matches_statsmodels():
    rng = np.random.default_rng(2)
    X = np.column_stack([np.ones(4000), rng.normal(size=(4000, 2))])
    y = (rng.random(4000) < 1 / (1 + np.exp(-X @ [-2, 0.5, -0.3]))).astype(float)
    assert lib.newton_logit(X, y) == pytest.approx(sm.Logit(y, X).fit(disp=0).params, abs=1e-5)


@pytest.mark.skipif(not (lib.CACHE / "rows.pkl").exists(), reason="run 01_build.py first")
def test_n4_planted_odds_ratio_is_recovered():
    v = lib.valid(lib.load("train", "Raw"))
    S = lib.same_day_sets(v)
    planted = np.zeros(S["Z"].shape[2])
    planted[0] = np.log(1.20)
    P = lib.clogit_probs(S, planted)
    u = np.random.default_rng([lib.SEED, 4]).random((len(P), 1))
    S["odd"] = (P.cumsum(1) < u).sum(1)
    assert 1.15 <= np.exp(lib.clogit_fit(S)[0]) <= 1.25
