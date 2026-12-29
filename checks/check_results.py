"""Arithmetic checks on the published aggregates, plus four checks made AFTER the results were known.

Reads only the JSON files in 산출물/. The hold-out rows are not opened again.
Optional: --train-rows <rows.pkl> recounts the training rows with plain pandas.
Run: python3 checks/check_results.py
"""
import argparse
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "산출물"
read = lambda p: json.loads((OUT / p).read_text(encoding="utf-8"))
curves, hold = read("app/curves.json")["strata"], read("app/holdout.json")
full, meta = read("holdout_eval.json"), read("app/meta.json")
key = lambda s: (s["equipment"], s["sex"], s["lift"])
BANDS = (0.80, 0.85, 0.90, 0.95, 1.00, 1.05)


def close(a, b, tol, what):
    assert abs(a - b) <= tol, f"{what}: {a} vs {b}"


def arithmetic():
    m = {x["model"]: x for x in hold["metrics"]}
    close(m["M"]["logloss_per_1000"] - m["B2"]["logloss_per_1000"], hold["delta_M_vs_B2"]["value"], 2e-4, "M-B2")
    cal = hold["calibration"]
    n = sum(c["n"] for c in cal)
    assert n == meta["holdout"]["lift_rows"]
    events = sum(c["n"] * c["obs"] for c in cal)
    close(events, meta["holdout"]["events"], n * 5e-5, "hold-out events")
    close(events / sum(c["n"] * c["pred"] for c in cal), m["M"]["obs_exp"], 0.02, "observed/expected")
    for s in curves:
        g = {c["r"]: c for c in s["grid"]}
        price = s["price_95_to_100"]
        close(1000 * (g[1.0]["p_same_day"] - g[0.95]["p_same_day"]), price["extra_bombs_per_1000"], 0.11, key(s))
        for c in s["grid"]:
            if c["p_same_day"] is not None:
                v = (1 - c["p_same_day"]) * (1 + s["share_of_total"] * c["gain"])
                close(v, c["v"], 2e-4, ("V", key(s), c["r"]))


def pooled():
    """Raw hold-out, all sexes and lifts together, by opener band."""
    print("\nRaw hold-out, all lifts pooled: band, n, three-miss rate per 1,000")
    for eq in ("Raw", "Single-ply"):
        for a in BANDS:
            x = [b for b in hold["bands"] if b["equipment"] == eq and b["r_from"] == a and b["bomb_rate"] is not None]
            n = sum(b["n"] for b in x)
            if n:
                ev = sum(b["n"] * b["bomb_rate"] for b in x)
                print(f"  {eq} {a:.2f}-{a + .05:.2f}  n={n:6d}  events~{ev:.0f}  {1000 * ev / n:.1f}  strata={len(x)}")


def which_curve():
    """After the results: does the full-model curve or the same-day curve sit closer to the 2025-26 band rates?"""
    print("\nMean absolute gap to hold-out band rates, per 1,000 (weighted by n)")
    for eq in ("Raw", "Single-ply"):
        gap, tot = {"p": 0.0, "p_same_day": 0.0}, 0
        for s in (s for s in curves if s["equipment"] == eq):
            for b in hold["bands"]:
                if (b["equipment"], b["sex"], b["lift"]) != key(s) or b["bomb_rate"] is None:
                    continue
                cells = [c for c in s["grid"] if b["r_from"] - 1e-9 <= c["r"] < b["r_to"] - 1e-9 and c["p"] is not None]
                w = sum(c["n_train"] for c in cells)
                if not w:
                    continue
                tot += b["n"]
                for k in gap:
                    pred = sum(c[k] * c["n_train"] for c in cells) / w
                    gap[k] += b["n"] * abs(1000 * (pred - b["bomb_rate"]))
        print(" ", eq, {k: round(v / tot, 2) for k, v in gap.items()})


def discounted_gain():
    """After the results: r and the gain share one denominator, so the gain slope may be too steep. Shrink it."""
    print("\nUpper end of the zone if only a share of the measured gain is real (margin 0.0025; None = no line)")
    for s in curves:
        row = {}
        for share in (1.0, 0.75, 0.5, 0.25, 0.0):
            c = [x for x in s["grid"] if x["support"]]
            V = [(1 - x["p_same_day"]) * (1 + share * s["share_of_total"] * x["gain"]) for x in c]
            top = max(range(len(V)), key=V.__getitem__)
            hi = top
            while hi < len(V) - 1 and V[hi + 1] >= V[top] - 0.0025:
                hi += 1
            row[share] = None if hi == len(V) - 1 else c[hi]["r"]
        print(" ", *key(s), row)


def band_cells(s, b):
    """Supported grid cells of stratum s inside hold-out band b, with their training weight."""
    cells = [c for c in s["grid"] if b["r_from"] - 1e-9 <= c["r"] < b["r_to"] - 1e-9 and c["support"] and c["p"] is not None]
    return cells, sum(c["n_train"] for c in cells)


def by_band():
    """After the results: model against 2025-26, by band, for every group. The page prints these pairs."""
    print("\nPer 1,000, by group and band: n, model, happened [95% range]")
    for s in curves:
        for b in hold["bands"]:
            if (b["equipment"], b["sex"], b["lift"]) != key(s) or b["bomb_rate"] is None:
                continue
            cells, w = band_cells(s, b)
            if w:
                pred = 1000 * sum(c["p"] * c["n_train"] for c in cells) / w
                print(f"  {s['equipment']} {s['sex']} {s['lift']} {b['r_from']:.2f}-{b['r_to']:.2f}  n={b['n']:5d}  {pred:.1f}  "
                      f"{1000 * b['bomb_rate']:.1f} [{1000 * b['lo']:.1f}, {1000 * b['hi']:.1f}]")


def gain_at(s, r):
    i = (r - 0.80) * 100
    lo = math.floor(i + 1e-6)
    f = max(0.0, i - lo)
    a, b = s["grid"][lo], s["grid"][lo if f < 1e-6 else lo + 1]
    assert a["support"] and b["support"], (key(s), r)
    return a["gain"] + f * (b["gain"] - a["gain"])


def kilograms():
    """After the results: the page's kilogram column, and its slope against 2025-26 band means (different lifters)."""
    print("\nFinal lift against the planned opener, kg, half to all of the gain")
    for eq, sex, lift, best, plan in (("Raw", "M", "Squat", 200, 195), ("Raw", "F", "Bench", 60, 60),
                                      ("Single-ply", "M", "Bench", 200, 190), ("Single-ply", "M", "Deadlift", 250, 245)):
        s = next(x for x in curves if key(x) == (eq, sex, lift))
        d = {k: best * (gain_at(s, (plan + k) / best) - gain_at(s, plan / best)) for k in (-10, -5, -2.5, 2.5, 5)}
        print(" ", eq, sex, lift, best, plan, {k: f"{v / 2:+.1f} to {v:+.1f}" for k, v in d.items()})
    print("Rise in final lift from one 5-point band to the next, share of best (weighted by the smaller n)")
    for eq in ("Raw", "Single-ply"):
        seen = curve = tot = 0.0
        for s in (s for s in curves if s["equipment"] == eq):
            row = {}
            for b in hold["bands"]:
                if (b["equipment"], b["sex"], b["lift"]) == key(s) and b["mean_gain"] is not None and b["bomb_rate"] is not None:
                    cells, w = band_cells(s, b)
                    if w:
                        row[round(b["r_from"], 2)] = (b["mean_gain"], sum(c["gain"] * c["n_train"] for c in cells) / w, b["n"])
            for a, (m, g, n) in row.items():
                nxt = row.get(round(a + 0.05, 2))
                if nxt:
                    w = min(n, nxt[2])
                    seen, curve, tot = seen + w * (nxt[0] - m), curve + w * (nxt[1] - g), tot + w
        print(f"  {eq}: 2025-26 {seen / tot:.4f}, curves {curve / tot:.4f}")


def limit():
    """The page's own rule: heaviest 2.5 kg step from 80% to 110% of best whose shown count is at or below the reader's limit."""
    print("\nHeaviest opener at or below a limit per 1,000 (men's raw squat, best 200 kg)")
    g = {round(c["r"], 2): c["p"] for c in next(s for s in curves if key(s) == ("Raw", "M", "Squat"))["grid"] if c["support"]}
    def shown(kg):
        i = kg / 2
        lo = math.floor(i + 1e-6)
        a = g[round(lo / 100, 2)]
        f = max(0.0, i - lo)
        return round(1000 * (a if f < 1e-6 else a + f * (g[round((lo + 1) / 100, 2)] - a)) + 1e-9, 1)
    for cap in (5, 8, 10, 12, 15):
        kg = max(k / 2 for k in range(320, 441, 5) if shown(k / 2) <= cap)
        print(f"  {cap}: {kg:g} kg, {shown(kg)}")


def total_only():
    """After the results: the line for a lifter who only needs a total (no gain counted), and the shown risk up to it."""
    print("\nRaw, only a total needed: line, highest shown risk up to it minus the group's lowest, per 1,000")
    for s in (s for s in curves if s["equipment"] == "Raw"):
        c = [x for x in s["grid"] if x["support"]]
        V = [1 - x["p_same_day"] for x in c]
        hi = V.index(max(V))
        while hi < len(V) - 1 and V[hi + 1] >= max(V) - 0.0025:
            hi += 1
        over = 1000 * (max(x["p"] for x in c[:hi + 1]) - min(x["p"] for x in c))
        assert 0.91 <= round(c[hi]["r"], 2) <= 0.95 and over <= 2.5, (key(s), c[hi]["r"], over)
        print(" ", *key(s), f"{c[hi]['r']:.2f}, {over:.2f}")
    s = next(x for x in curves if key(x) == ("Raw", "M", "Squat"))
    g = {round(x["r"], 2): x["p"] for x in s["grid"]}
    line = 1000 * (g[0.91] + 0.25 * (g[0.92] - g[0.91]))
    d = {kg: 200 * (gain_at(s, kg / 200) - gain_at(s, 0.9125)) for kg in (195, 200)}
    print(f"  men's squat, best 200 kg: 182.5 kg shows {line:.1f}; final lift against it", {k: f"{v / 2:+.1f} to {v:+.1f} kg" for k, v in d.items()})


def table():
    print("\nper 1,000: display curve (p) at .90 .95 1.00 1.05 | p step .95->1.00 | same-day step [95% CI] | opener=final best at 1.00")
    for s in curves:
        g, pr = {c["r"]: c for c in s["grid"]}, s["price_95_to_100"]
        f = lambda r: "-" if g[r]["p"] is None else f"{1000 * g[r]['p']:.1f}"
        print(" ", *key(s), f(.9), f(.95), f(1.0), f(1.05), "|", f"{1000 * (g[1.0]['p'] - g[.95]['p']):+.1f}", "|",
              f"{pr['extra_bombs_per_1000']:+.1f} [{pr['lo']:.1f}, {pr['hi']:.1f}]", "|", g[1.0]["opener_is_final_best"])


def recount(path):
    """Independent of lib.py: plain pandas on the training rows only."""
    import pandas as pd
    d = pd.read_pickle(path)
    d = d[(d.date >= "2012-01-01") & (d.date <= "2024-12-31") & (d.equipment == "Raw")]
    d = d[d.pb.notna() & d.r.between(0.5, 1.5) & ~d.contra]
    assert (len(d), int(d.bomb.sum()), d.entry.nunique(), d.lifter.nunique()) == (
        meta["train"]["lift_rows"], meta["train"]["events"], meta["train"]["entries"], meta["train"]["lifters"])
    # one-step odds ratio check: conditional likelihood of the single failed lift, r only, by golden-section search
    k = d.groupby("entry").bomb.agg(["size", "sum"])
    e = d[d.entry.isin(k.index[(k["size"] == 3) & (k["sum"] == 1)])].sort_values(["entry", "lift"])
    R = e.r.to_numpy().reshape(-1, 3) / 0.05
    hit = e.bomb.to_numpy(float).reshape(-1, 3)
    import numpy as np
    shares = hit.mean(0)
    best = max(np.arange(0, 1.2, 0.01), key=lambda b: fitted(np, R, hit, shares, b))
    print(f"\nRecount matches. Same-day odds ratio per +5 points, r and lift only, {len(R)} entries: {math.exp(best):.2f}")
    hi, lo = d[d.r.between(1.0, 1.05, inclusive="left")].bomb.mean(), d[d.r.between(0.9, 0.95, inclusive="left")].bomb.mean()
    print(f"Raw training three-miss rate per 1,000: .90-.95 {1000 * lo:.1f}, 1.00-1.05 {1000 * hi:.1f}")
    miss = d[(d.a1 < 0) & d.a2.notna()]
    up = miss.a2.abs() > miss.a1.abs()
    print("after a missed opener, crude three-miss rate, same weight / heavier:",
          round(miss[~up].bomb.mean(), 4), round(miss[up].bomb.mean(), 4), (~up).sum(), up.sum())
    print("  median r of the missed opener, same weight / heavier:", round(miss[~up].r.median(), 4), round(miss[up].r.median(), 4))


def fitted(np, R, hit, shares, b):
    """Profile log-likelihood at slope b, lift intercepts solved by iterative scaling."""
    a = np.log(shares)
    for _ in range(60):
        eta = a + b * (R - R.mean())
        P = np.exp(eta - eta.max(1, keepdims=True))
        P /= P.sum(1, keepdims=True)
        a = a + np.log(shares / P.mean(0))
    return float((hit * np.log(P)).sum())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-rows")
    a = ap.parse_args()
    arithmetic()
    print("arithmetic ok; hold-out runs logged:", full["runs"])
    pooled(); which_curve(); discounted_gain(); by_band(); kilograms(); limit(); total_only(); table()
    if a.train_rows:
        recount(a.train_rows)
