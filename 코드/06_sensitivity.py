"""Train-period robustness table: odds ratio per +5 points and the Raw male squat line (design section 8)."""
import importlib

import numpy as np

import lib

train_mod = importlib.import_module("02_train")


def variants(rows):
    base = rows[rows.date.between(*lib.TRAIN)]
    raw = base[base.equipment == "Raw"]

    def swap(t, s):
        t = t.drop(columns=["r", "pb", "pb_age"]).rename(columns={"r" + s: "r", "pb" + s: "pb", "pb_age" + s: "pb_age"})
        return t

    yield "base", raw, "bomb"
    yield "pb_365_days", swap(raw, "365"), "bomb"
    yield "pb_all_time", swap(raw, "all"), "bomb"
    yield "pb_age_at_most_180_days", raw[raw.pb_age <= 180], "bomb"
    yield "bomb_means_no_successful_attempt", raw, "bomb_wide"
    yield "bench_deadlift_only", raw[raw.lift > 0], "bomb"
    yield "2022_to_2024", raw[raw.date >= "2022-01-01"], "bomb"
    yield "without_usapl", raw[~raw.usapl], "bomb"
    yield "single_ply", base[base.equipment == "Single-ply"], "bomb"
    yield "all_three_openers_recorded_filter", raw[raw.all3open], "bomb"


def main():
    rows = lib.load()
    rows = rows[rows.date <= lib.TRAIN[1]]
    out = []
    for name, t, bomb in variants(rows):
        v = lib.valid(t)
        if bomb != "bomb":
            v = v.assign(bomb=v[bomb])
        o = lib.day_or(v)
        line = None
        squat = ((v.sex == "M") & (v.lift == 0)).to_numpy()
        if squat.any():
            fp = lib.feature_params(v)
            X = lib.design(v, fp, "M")
            coef = lib.newton_logit(X, v.bomb.to_numpy(float))
            p_m = train_mod.stratum_grid(X, coef, [(np.flatnonzero(squat), 0)])[0]
            r, y = v.r.to_numpy()[squat], v.bomb.to_numpy(float)[squat]
            support = np.array([(np.abs(r - g) <= 0.01 + 1e-9).sum() >= 500 and y[np.abs(r - g) <= 0.05 + 1e-9].sum() >= 10
                                for g in lib.GRID])
            f = lib.clogit_fit(lib.same_day_sets(v, "spline"))[:3]
            h = lib.fe_fit(lib.gain_stats(v, "spline"))[:3]
            p, G = lib.stratum_curves(float(p_m[lib.GRID == lib.R0][0]), f, h)
            line = lib.safe_line(p, G, float(np.nanmedian(v.share[squat])), support)[0]
        out.append({"name": name, "or": o["or"], "lo": o["lo"], "hi": o["hi"], "line_raw_m_squat": line, "n": o["n"]})
        print(name, round(o["or"], 4), round(o["lo"], 4), round(o["hi"], 4), line, o["n"])
    lib.write_json(lib.OUT / "sensitivity_eval.json", lib.clean(out), rounded=False)


if __name__ == "__main__":
    with lib.timed("06_sensitivity"):
        main()
