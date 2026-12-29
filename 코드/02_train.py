"""Prediction models and baselines on 2012-2024 (design section 3, hypothesis H1)."""
import numpy as np
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier

import lib

MODELS = ["B0", "B1", "B2", "M"]
M_REPS = 200


def hgb_matrix(d):
    return np.column_stack([d.lift, d.sex == "M", np.log1p(d.n_prior), np.log1p(d.gap), np.log1p(d.pb_age), d.lom,
                            d.lom_na, d.prior_bomb, d.age, d.bw, d.r]).astype(float)


def fit_hgb(d):
    return HistGradientBoostingClassifier(early_stopping=True, random_state=lib.SEED).fit(hgb_matrix(d), d.bomb)


def logloss(y, p):
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return float(-1000 * np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def cross_validate(d, fp):
    """5-fold by lifter. Reported only; never used to pick a model."""
    fold = np.random.default_rng([lib.SEED, 5]).integers(0, 5, d.lifter.max() + 1)[d.lifter]
    y = d.bomb.to_numpy(float)
    out = {}
    for m in MODELS:
        X = lib.design(d, fp, m)
        p = np.zeros(len(d))
        for k in range(5):
            p[fold == k] = expit(X[fold == k] @ lib.newton_logit(X[fold != k], y[fold != k]))
        out[m] = logloss(y, p)
    return out


def stratum_grid(X, b, strata):
    """Average M prediction at every grid r for each (sex, lift), over that stratum's covariates."""
    base_cols = X.shape[1] - 9
    basis = lib.rcs(lib.GRID, lib.KNOTS)
    out = np.zeros((len(strata), len(lib.GRID)))
    for i, (rows, lift) in enumerate(strata):
        base = X[rows, :base_cols] @ b[:base_cols]
        add = basis @ b[base_cols + 3 * lift: base_cols + 3 * lift + 3]
        out[i] = [expit(base + a).mean() for a in add]
    return out


def main():
    out, cache = {}, {}
    for eq in lib.EQUIPMENT:
        d = lib.valid(lib.load("train", eq))
        fp = lib.feature_params(d)
        y = d.bomb.to_numpy(float)
        coef = {m: lib.newton_logit(lib.design(d, fp, m), y) for m in MODELS}
        strata = [(np.flatnonzero((d.sex == s) & (d.lift == l)), l) for s in lib.SEXES for l in range(3)]
        X = lib.design(d, fp, "M")
        grid = stratum_grid(X, coef["M"], strata)
        reps = {}
        for name, stream in lib.CLUSTERS:
            ids = d[name].factorize()[0]
            reps[name] = np.array([stratum_grid(X, lib.newton_logit(X, y, lib.boot_weights(ids, k, stream * 10), coef["M"],
                                                                    tol=1e-6), strata) for k in range(M_REPS)])
        c = fit_hgb(d)
        out[eq] = {"n": len(d), "events": int(y.sum()), "lifters": int(d.lifter.nunique()),
                   "feature_params": fp, "coef": {m: coef[m].tolist() for m in MODELS},
                   "hgb_iterations": int(c.n_iter_),
                   "cv_logloss_per_1000": cross_validate(d, fp),
                   "train_logloss_per_1000": {m: logloss(y, expit(lib.design(d, fp, m) @ coef[m])) for m in MODELS}}
        cache[eq] = {"grid": grid, "reps": reps}
        print(eq, out[eq]["n"], out[eq]["events"], out[eq]["cv_logloss_per_1000"])
    lib.write_json(lib.OUT / "train.json", out, rounded=False)
    import pickle
    (lib.CACHE / "m_grid.pkl").write_bytes(pickle.dumps(cache))


if __name__ == "__main__":
    with lib.timed("02_train"):
        main()
