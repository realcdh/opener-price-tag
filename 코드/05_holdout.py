"""One-time evaluation on 2025-01-01..2026-12-20 with the frozen 2012-2024 models (design section 8)."""
import argparse
import importlib
import json
import math
from datetime import datetime, timezone

import numpy as np
from scipy.special import expit
from sklearn.metrics import roc_auc_score

import lib

train_mod = importlib.import_module("02_train")
freeze = importlib.import_module("04_freeze")
LOG = lib.OUT / "holdout_log.jsonl"


def open_holdout(reason):
    if not freeze.PATH.exists():
        raise SystemExit("run 04_freeze.py first")
    frozen = lib.read_json(freeze.PATH)
    changed = [k for k, v in freeze.current_hashes().items() if frozen["sha256"].get(k) != v]
    if changed:
        raise SystemExit(f"files changed since the freeze: {changed}")
    runs = len(LOG.read_text().splitlines()) if LOG.exists() else 0
    if runs and not reason:
        raise SystemExit(f"hold-out already evaluated {runs} time(s); pass --rerun \"<reason>\"")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"run": runs + 1, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "reason": reason or "planned single evaluation", "freeze_utc": frozen["utc"]},
                           ensure_ascii=False) + "\n")
    return runs + 1


def metrics(y, p, base):
    logit = np.log(np.clip(p, 1e-12, 1 - 1e-12) / (1 - np.clip(p, 1e-12, 1 - 1e-12)))
    X = np.column_stack([np.ones(len(y)), logit])
    slope = lib.newton_logit(X, y)[1] if np.ptp(logit) > 0 else np.nan
    return {"logloss_per_1000": train_mod.logloss(y, p),
            "brier_skill": 1 - np.mean((p - y) ** 2) / np.mean((base - y) ** 2),
            "auc": roc_auc_score(y, p), "obs_exp": y.sum() / p.sum(), "cal_slope": slope}


def predict(rows_eq, eq, train_json):
    t = train_json[eq]
    y = rows_eq.bomb.to_numpy(float)
    P = {m: expit(lib.design(rows_eq, t["feature_params"], m) @ np.array(c)) for m, c in t["coef"].items()}
    hgb = train_mod.fit_hgb(lib.valid(lib.load("train", eq)))
    P["C"] = hgb.predict_proba(train_mod.hgb_matrix(rows_eq))[:, 1]
    return y, P


def evaluate(eq, rows, train_json, within):
    d = lib.valid(rows[(rows.equipment == eq) & rows.date.between(*lib.HOLDOUT)])
    y, P = predict(d, eq, train_json)
    met = [{"model": m, **metrics(y, P[m], P["B0"])} for m in ["B0", "B1", "B2", "M", "C"]]

    def ll(p):
        p = np.clip(p, 1e-12, 1 - 1e-12)
        return -1000 * (y * np.log(p) + (1 - y) * np.log(1 - p))

    delta = ll(P["M"]) - ll(P["B2"])
    cl = {n: d[n].factorize()[0] for n, _ in lib.CLUSTERS}
    dec = np.minimum((np.argsort(np.argsort(P["M"], kind="stable")) * 10) // len(y), 9)

    def stats(w):
        num = np.bincount(dec, weights=w * y, minlength=10)
        den = np.bincount(dec, weights=w, minlength=10)
        return np.concatenate([[w @ delta / w.sum()], num / den])

    reps = lib.bootstrap(stats, cl, 2000, offset=7)
    lo, hi, _ = lib.interval(reps)
    wider = lib.interval({n: v[:, 0] for n, v in reps.items()})[2]  # cluster behind the reported M-B2 interval
    calibration = [{"decile": i + 1, "pred": P["M"][dec == i].mean(), "obs": y[dec == i].mean(),
                    "lo": lo[i + 1], "hi": hi[i + 1], "n": int((dec == i).sum())} for i in range(10)]

    bands, split = [], []

    def band(sex, lift, t, a, b, closed_right=False):
        m = (t.r >= a - 1e-9) & ((t.r <= b + 1e-9) if closed_right else (t.r < b - 1e-9))
        x = t[m]
        row = {"equipment": eq, "sex": sex, "lift": lib.LIFTS[lift], "r_from": a, "r_to": b, "n": len(x),
               "bomb_rate": None, "lo": None, "hi": None, "mean_gain": None}
        if len(x) >= 200:
            z = x.bomb.to_numpy(float)
            ids = {n: x[n].factorize()[0] for n, _ in lib.CLUSTERS}
            l, h, _ = lib.interval(lib.bootstrap(lambda w: np.array([w @ z / w.sum()]), ids, 500, offset=8))
            row.update(bomb_rate=z.mean(), lo=l[0], hi=h[0], mean_gain=x.g.mean())
        return row

    for sex in lib.SEXES:
        for l, lift in enumerate(lib.LIFTS):
            t = d[(d.sex == sex) & (d.lift == l)]
            for a in (0.80, 0.85, 0.90, 0.95, 1.00, 1.05):
                bands.append(band(sex, l, t, a, round(a + 0.05, 2)))
            line = next(s["line"] for s in within[eq]["strata"] if s["sex"] == sex and s["lift"] == lift)
            if line["value"] is not None:
                split += [{**band(sex, l, t, 0.5, line["value"], True), "side": "at_or_below_line"},
                          {**band(sex, l, t, line["value"] + 1e-6, 1.5, True), "side": "above_line"}]

    day = lib.day_or(d)
    change = lib.change_check(lib.change_pairs(rows[(rows.equipment == eq) & (rows.date <= lib.HOLDOUT[1])])
                              .query("date >= @lib.HOLDOUT[0]"))
    return {"n": len(d), "events": int(y.sum()), "entries": int(d.entry.nunique()), "lifters": int(d.lifter.nunique()),
            "metrics": met,
            "delta_M_vs_B2": {"value": float(delta.mean()), "lo": lo[0], "hi": hi[0],
                              "cluster": wider},
            "calibration": calibration, "bands": bands, "line_split": split, "within_day": day, "change_check": change}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", metavar="REASON")
    run = open_holdout(ap.parse_args().rerun)
    rows = lib.load()
    train_json, within = lib.read_json(lib.OUT / "train.json"), lib.read_json(lib.OUT / "within.json")
    out = {"runs": run, **{eq: evaluate(eq, rows, train_json, within) for eq in lib.EQUIPMENT}}
    lib.write_json(lib.OUT / "holdout_eval.json", lib.clean(out), rounded=False)
    r = out["Raw"]
    print(json.dumps(lib.clean({k: r[k] for k in ("n", "events", "metrics", "delta_M_vs_B2", "within_day", "change_check")})))


if __name__ == "__main__":
    with lib.timed("05_holdout"):
        main()
