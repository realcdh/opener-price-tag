"""Same-day comparison, change check, gain, the line, controls and the rescue analysis (design 4 and 6). Train only."""
import math
import pickle

import numpy as np
from scipy.special import expit

import lib

B = 1000


def controls(rows, v):
    """N1 earlier lift, N2 previous meet, N3 shuffle (N4 is a pytest)."""
    fp = lib.feature_params(v)
    ok_squat = v[(v.lift == 0) & ~v.bomb].set_index("entry").r
    n1 = {}
    for l in (1, 2):
        d = v[(v.lift == l) & v.entry.isin(ok_squat.index)]
        X = np.column_stack([lib.design(d, fp, "B1"), d.r / 0.05, ok_squat.loc[d.entry].to_numpy() / 0.05])
        b = lib.newton_logit(X, d.bomb.to_numpy(float))
        n1[lib.LIFTS[l]] = {"own_beta": float(b[-2]), "squat_beta": float(b[-1]), "n": len(d),
                            "ratio": abs(float(b[-1] / b[-2]))}
    ratio1 = max(x["ratio"] for x in n1.values())

    pairs = lib.change_pairs(rows)
    pairs = pairs[pairs.date.between(*lib.TRAIN)]
    X = np.column_stack([lib.within_matrix(pairs), pairs.r_prev / 0.05])
    S = lib.clogit_sets(pairs.entry.to_numpy(), pairs.lift.to_numpy(), pairs.bomb.to_numpy(float), X)
    b = lib.clogit_fit(S)
    n2 = {"beta_now": float(b[0]), "beta_prev": float(b[-1]), "n": len(S["s"]), "ratio": abs(float(b[-1] / b[0]))}

    S = lib.same_day_sets(v)
    Z, mask = S["Z"], S["mask"]
    E = len(Z)
    lift_mean = (Z[:, :, 0] * mask).sum(0) / mask.sum(0)
    centered = np.where(mask, Z[:, :, 0] - lift_mean, 0.0)
    order_now = np.argsort(np.where(mask, np.arange(3), 9), axis=1, kind="stable")  # filled slots, then empty
    rng = np.random.default_rng([lib.SEED, 3])
    betas, Zp = [], Z.copy()
    ix = np.arange(E)[:, None]
    for _ in range(200):
        order_new = np.argsort(np.where(mask, rng.random((E, 3)), 9), axis=1)  # same slots, shuffled
        shuffled = np.zeros((E, 3))
        shuffled[ix, order_now] = centered[ix, order_new]
        Zp[:, :, 0] = shuffled
        betas.append(lib.clogit_fit({**S, "Z": Zp})[0])
    n3 = {"mean_beta": float(np.mean(betas)), "sd_beta": float(np.std(betas)), "reps": 200}
    return {"N1": {**n1, "ratio": ratio1, "pass": ratio1 <= 1 / 3},
            "N2": {**n2, "pass": n2["ratio"] <= 1 / 3},
            "N3": {**n3, "pass": abs(n3["mean_beta"]) < 0.02}}


def rescue(v):
    """Design 4-5: after a missed opener, repeat the weight or go up."""
    d = v[(v.a1 < 0) & v.a2.notna()]
    up, same = d.a2.abs() > d.a1.abs(), d.a2.abs() == d.a1.abs()
    lower = int((~up & ~same).sum())
    d = d[up | same].reset_index(drop=True)
    up = (d.a2.abs() > d.a1.abs()).to_numpy(float)
    fp = lib.feature_params(v)
    X = np.column_stack([up, lib.design(d, fp, "M")])
    y = d.bomb.to_numpy(float)
    b = lib.newton_logit(X, y)
    masks = [(d.lift == l).to_numpy() for l in range(3)]

    def diff(beta):
        eta = X @ beta - up * beta[0]
        delta = expit(eta + beta[0]) - expit(eta)
        return np.array([delta[m].mean() for m in masks])

    cl = {n: d[n].factorize()[0] for n, _ in lib.CLUSTERS}
    lo, hi, _ = lib.interval(lib.bootstrap(lambda w: diff(lib.newton_logit(X, y, w, b, tol=1e-6)), cl, 200, offset=5))
    est = diff(b)
    out = []
    for l, name in enumerate(lib.LIFTS):
        m = masks[l]
        out.append({"lift": name, "n_repeat": int((m & (up == 0)).sum()), "n_increase": int((m & (up == 1)).sum()),
                    "fail_repeat": float(y[m & (up == 0)].mean()), "fail_increase": float(y[m & (up == 1)].mean()),
                    "risk_diff": float(est[l]), "lo": float(lo[l]), "hi": float(hi[l])})
    return out, lower


def one_equipment(eq, v, m_cache):
    S = lib.same_day_sets(v, "spline")
    f = lib.clogit_fit(S)
    G = lib.gain_stats(v, "spline")
    h = lib.fe_fit(G)
    cl_s = lib.entry_clusters(v, S["entry"])
    cl_g = lib.entry_clusters(v, G["entry"])
    f_reps = lib.bootstrap(lambda w: lib.clogit_fit(S, w, f)[:3], cl_s, B)
    h_reps = lib.bootstrap(lambda w: lib.fe_fit(G, w)[:3], cl_g, B, offset=1)

    gl = lib.gain_stats(v)
    g_lin = lib.fe_fit(gl)[0]
    glo, ghi, _ = lib.interval(lib.bootstrap(lambda w: lib.fe_fit(gl, w)[:1], lib.entry_clusters(v, gl["entry"]), B, offset=2))

    by_lift = lib.clogit_fit(lib.same_day_sets(v, "by_lift"))

    strata = []
    for si, sex in enumerate(lib.SEXES):
        for l, lift in enumerate(lib.LIFTS):
            i = si * 3 + l
            t = v[(v.sex == sex) & (v.lift == l)]
            r, y = t.r.to_numpy(), t.bomb.to_numpy(float)
            near = [np.abs(r - g) <= 0.01 + 1e-9 for g in lib.GRID]
            n_train = np.array([m.sum() for m in near])
            events_near = np.array([y[np.abs(r - g) <= 0.05 + 1e-9].sum() for g in lib.GRID])
            support = (n_train >= 500) & (events_near >= 10)
            observed = np.array([y[m].mean() if m.any() else np.nan for m in near])
            done = t.g.notna().to_numpy()  # rows with at least one successful attempt
            opened_best = (t.best == t.a1.abs()).to_numpy()
            opener_is_best = np.array([opened_best[m & done].mean() if (m & done).any() else np.nan for m in near])
            w_share = float(np.nanmedian(t.share))

            p_m = m_cache["grid"][i]
            i0, i1 = int(np.flatnonzero(lib.GRID == lib.R0)[0]), int(np.flatnonzero(lib.GRID == 1.0)[0])
            p0 = float(p_m[i0])
            p, G_ = lib.stratum_curves(p0, f[:3], h[:3])
            U, zone, reason = lib.safe_line(p, G_, w_share, support)

            U_reps, p_reps, G_reps, price, m_lohi = {}, {}, {}, {}, {}
            no_line = 0.0
            for name, _ in lib.CLUSTERS:
                pm = m_cache["reps"][name][:, i, :]
                us, ps, gs = [], [], []
                for k in range(B):
                    pk, gk = lib.stratum_curves(float(pm[k % len(pm), i0]), f_reps[name][k], h_reps[name][k])
                    u = lib.safe_line(pk, gk, w_share, support)[0]
                    us.append(np.nan if u is None else u)
                    ps.append(pk)
                    gs.append(gk)
                U_reps[name] = np.array(us)
                p_reps[name] = np.array(ps)
                G_reps[name] = np.array(gs)
                price[name] = np.column_stack([1000 * (p_reps[name][:, i1] - p_reps[name][:, i0]),
                                               100 * G_reps[name][:, i1]])
                no_line = max(no_line, float(np.isnan(U_reps[name]).mean()))
            lo = hi = None
            if not any(np.isnan(x).all() for x in U_reps.values()):
                lo, hi, _ = lib.interval(U_reps)
            if reason == "ok" and (lo is None or hi - lo > 0.10 + 1e-9 or no_line > 0.20):
                reason = "wide"
            price_lo, price_hi, _ = lib.interval(price)
            gain_lo, gain_hi, _ = lib.interval(G_reps)
            mp_lo, mp_hi, _ = lib.interval({n: m_cache["reps"][n][:, i, :] for n, _ in lib.CLUSTERS})
            direction_differs = np.sign(p_m[i1] - p_m[i0]) != np.sign(p[i1] - p[i0])
            if direction_differs:
                reason = "H2_failed"
            V = (1 - p) * (1 + w_share * G_)
            strata.append({
                "equipment": eq, "sex": sex, "lift": lift, "share_of_total": w_share, "p0": p0,
                "line": {"value": U if reason == "ok" else None, "lo": lo, "hi": hi, "reason": reason},
                "line_point": U, "no_line_share_of_replicates": no_line, "safe_zone": zone,
                "price_95_to_100": {
                    "extra_bombs_per_1000": 1000 * (p[i1] - p[i0]), "lo": price_lo[0], "hi": price_hi[0],
                    "final_best_change_pct": 100 * G_[i1], "glo": price_lo[1], "ghi": price_hi[1],
                    "supported": bool(support[i0] and support[i1])},
                "grid": [{"r": float(g), "support": bool(support[k]), "n_train": int(n_train[k]),
                          "events_near": int(events_near[k]), "p": p_m[k], "p_lo": mp_lo[k], "p_hi": mp_hi[k],
                          "gain": G_[k], "gain_lo": gain_lo[k], "gain_hi": gain_hi[k], "v": V[k],
                          "observed_train": observed[k], "p_same_day": p[k],
                          "opener_is_final_best": opener_is_best[k]} for k, g in enumerate(lib.GRID)],
            })
            print(eq, sex, lift, "line", U, reason)
    return {"f_spline": f[:3].tolist(), "h_spline": h[:3].tolist(), "by_lift_spline": by_lift[:9].tolist(),
            "gain_per_5pt": {"value": float(g_lin), "lo": float(glo[0]), "hi": float(ghi[0]), "n": len(gl["Xy"])},
            "strata": strata}


def main():
    rows = lib.load()
    rows = rows[rows.date <= lib.TRAIN[1]]  # nothing from the hold-out period enters this step
    m_cache = pickle.loads((lib.CACHE / "m_grid.pkl").read_bytes())
    out = {}
    for eq in lib.EQUIPMENT:
        r = rows[rows.equipment == eq]
        v = lib.valid(r)
        v = v[v.date >= lib.TRAIN[0]].reset_index(drop=True)
        out[eq] = {"within_day": lib.day_or(v), "change_check": lib.change_check(lib.change_pairs(r)),
                   **one_equipment(eq, v, m_cache[eq])}
        print(eq, "same day", out[eq]["within_day"], "change", out[eq]["change_check"], "gain", out[eq]["gain_per_5pt"])
        if eq == "Raw":
            out["controls"] = controls(r, v)
            print("controls", out["controls"])
            out["rescue"], out["rescue_lower_attempts"] = rescue(v)
    lib.write_json(lib.OUT / "within.json", lib.clean(out), rounded=False)
    if not out["controls"]["N3"]["pass"]:
        raise SystemExit("N3 shuffle control failed: code defect, stopping (design section 6)")


if __name__ == "__main__":
    with lib.timed("03_within"):
        main()
