"""Shared constants, numerics (splines, Newton solvers, cluster bootstrap) and I/O."""
import hashlib
import json
import math
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent
RAW = ROOT / "원자료"
OUT = ROOT / "산출물"
APP = OUT / "app"
CACHE = CODE / ".cache"

SEED = 20261228
ZIP_NAME = "openipf-2026-12-26-a3d94123.zip"
DATA_VERSION = "openipf-2026-12-26-a3d94123"
ZIP_SHA = "368e646ff5041f1b5adba867c0b2a7b0a133389e56d048fdb5492d7727eca438"
ZIP_BYTES = 69_347_488
CSV_SHA = "6ab94e1789469749b7d5d7bd0fbe9244ce397b85b0f9ee276e4159543dfa6dfe"
N_ROWS, N_COLS = 1_558_702, 42
LAST_DATE = "2026-12-20"
URL = "https://openpowerlifting.gitlab.io/opl-csv/files/openipf-latest.zip"
ATTRIBUTION = ("This page uses data from the OpenPowerlifting project, https://www.openpowerlifting.org. "
               "You may download a copy of the data at https://gitlab.com/openpowerlifting/opl-data.")

TRAIN = ("2012-01-01", "2024-12-31")
HOLDOUT = ("2025-01-01", "2026-12-20")
LIFTS = ["Squat", "Bench", "Deadlift"]
SEXES = ["F", "M"]
EQUIPMENT = ["Raw", "Single-ply"]
KNOTS = [0.80, 0.90, 0.97, 1.08]
GRID = np.round(np.arange(80, 111) / 100, 2)
R0 = 0.95
MARGIN = 0.0025


# ---------------------------------------------------------------- io
def clean(o):
    """NaN -> null, floats to 4 decimals, numpy scalars to python."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return round(float(o), 4) if math.isfinite(o) else None
    return o


def write_json(path, obj, rounded=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(obj) if rounded else obj, ensure_ascii=False, allow_nan=False,
                               separators=(",", ":")), encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


@contextmanager
def timed(step):
    t = time.time()
    yield
    p = OUT / "timing.json"
    d = read_json(p) if p.exists() else {}
    d[step] = round(time.time() - t, 1)
    write_json(p, d, rounded=False)
    print(f"[{step}] {d[step]} s")


def load(period=None, equipment=None):
    """Lift-rows written by 01_build.py. period: 'train' | 'holdout' | None."""
    d = pd.read_pickle(CACHE / "rows.pkl")
    if period:
        lo, hi = TRAIN if period == "train" else HOLDOUT
        d = d[(d.date >= lo) & (d.date <= hi)]
    if equipment:
        d = d[d.equipment == equipment]
    return d.reset_index(drop=True)


def valid(d, r="r", pb="pb"):
    return d[d[pb].notna() & d[r].between(0.5, 1.5) & ~d.contra].reset_index(drop=True)


# ---------------------------------------------------------------- features
def rcs(x, knots):
    """Restricted cubic spline basis (Harrell): x plus len(knots)-2 nonlinear terms."""
    x = np.asarray(x, float)
    t = np.asarray(knots, float)
    k = len(t)
    cols = [x]
    scale = (t[-1] - t[0]) ** 2
    cube = lambda v: np.clip(v, 0, None) ** 3
    for j in range(k - 2):
        cols.append((cube(x - t[j])
                     - cube(x - t[-2]) * (t[-1] - t[j]) / (t[-1] - t[-2])
                     + cube(x - t[-1]) * (t[-2] - t[j]) / (t[-1] - t[-2])) / scale)
    return np.column_stack(cols)


def feature_params(d):
    """Quantities learned on the training rows only."""
    return {"age_knots": [float(v) for v in np.nanquantile(d.age, [0.05, 0.35, 0.65, 0.95])],
            "bw_median": float(np.nanmedian(d.bw))}


def design(d, fp, model):
    """Design matrix for B0, B1, B2, M. No intercept: the six lift x sex dummies cover it."""
    cell = d.lift.to_numpy() * 2 + (d.sex.to_numpy() == "M")
    X = [np.eye(6)[cell]]
    if model != "B0":
        age_na = d.age.isna().to_numpy()
        age = rcs(np.where(age_na, fp["age_knots"][1], d.age), fp["age_knots"])
        age[age_na] = 0
        bw = d.bw.fillna(fp["bw_median"]).to_numpy()
        X.append(np.column_stack([
            np.log1p(d.n_prior), np.log1p(d.gap), np.log1p(d.pb_age), d.lom, d.lom_na, d.prior_bomb,
            age, age_na, np.log(bw), d.bw.isna()]).astype(float))
    if model == "B2":
        X.append((d.r.to_numpy() > 0.91).astype(float)[:, None])
    if model == "M":
        s = rcs(d.r, KNOTS)
        X.append(np.column_stack([s * (d.lift.to_numpy() == k)[:, None] for k in range(3)]))
    return np.column_stack(X)


# ---------------------------------------------------------------- solvers
def newton_logit(X, y, w=None, beta=None, tol=1e-8, max_iter=200, ridge=None):
    """Unpenalised weighted logistic regression. The 1e-8 ridge only guards all-zero columns.

    Design section 3 fallback: if it does not converge, L2 with C=100 on standardised columns (and say so).
    The six leading lift x sex dummies (intercepts) are never penalised.
    """
    penalty = 1e-8 if ridge is None else ridge
    w = np.ones(len(y)) if w is None else w
    b = np.zeros(X.shape[1]) if beta is None else beta.copy()
    if beta is None:  # start at the base rate
        p = np.average(y, weights=w)
        b = np.linalg.lstsq(X[:5000], np.full(min(len(y), 5000), math.log(p / (1 - p))), rcond=None)[0]
    def loglik(beta):
        eta = X @ beta
        return w @ (y * eta - np.logaddexp(0, eta)) - 0.5 * (penalty * beta ** 2).sum()

    now = loglik(b)
    for _ in range(max_iter):
        p = expit(X @ b)
        g = X.T @ (w * (y - p)) - penalty * b
        H = (X * (w * p * (1 - p))[:, None]).T @ X + np.diag(np.broadcast_to(penalty, len(b)))
        step = np.linalg.solve(H, g)
        if np.abs(step).max() < tol or abs(g @ step) < 1e-7:
            return b + step
        t = min(1.0, 5.0 / np.abs(step).max())
        while (new := loglik(b + t * step)) < now and t > 1e-6:  # backtrack instead of overshooting
            t /= 2
        b, now = b + t * step, new
    if ridge is not None:
        raise RuntimeError("logistic regression did not converge")
    lam = X.var(0) / 100 + 1e-8
    lam[:6] = 1e-8
    print("WARNING: unpenalised fit did not converge; using L2 C=100 on standardised columns", flush=True)
    return newton_logit(X, y, w, beta, tol, max_iter, lam)


def clogit_sets(entry, lift, bomb, X):
    """Pad entries with >=2 lift-rows of which some (not all) bombed into (E, 3, p) arrays.

    s = +1: exactly one bombed lift, P = softmax(eta) of that lift.
    s = -1: two of three bombed, P = softmax(-eta) of the lift that survived.
    """
    codes, uniq = pd.factorize(entry)
    n = np.bincount(codes)
    nb = np.bincount(codes, weights=bomb).astype(int)
    keep = (n >= 2) & (nb > 0) & (nb < n)
    rows = keep[codes]
    new = np.cumsum(keep) - 1
    e = new[codes[rows]]
    slot = np.asarray(lift)[rows]
    E = int(keep.sum())
    Z = np.zeros((E, 3, X.shape[1]))
    mask = np.zeros((E, 3), bool)
    failed = np.zeros((E, 3), bool)
    Z[e, slot] = X[rows]
    mask[e, slot] = True
    failed[e, slot] = np.asarray(bomb)[rows] > 0
    s = np.where(failed.sum(1) == 1, 1.0, -1.0)
    odd = np.where(s[:, None] > 0, failed, mask & ~failed).argmax(1)
    return {"Z": Z, "mask": mask, "s": s, "odd": odd, "entry": np.asarray(uniq)[keep]}


def clogit_probs(S, b):
    """Probability of each slot being the odd one (the only failed lift, or the only survivor)."""
    eta = np.where(S["mask"], S["s"][:, None] * (S["Z"] @ b), -np.inf)
    eta -= eta.max(1, keepdims=True)
    P = np.exp(eta)
    return P / P.sum(1, keepdims=True)


def clogit_fit(S, w=None, beta=None, tol=1e-8, max_iter=200):
    Z, mask, sign, odd = S["Z"], S["mask"], S["s"], S["odd"]
    E, _, p = Z.shape
    w = np.ones(E) if w is None else w
    b = np.zeros(p) if beta is None else beta.copy()
    ix = np.arange(E)

    def loglik(beta):
        eta = np.where(mask, sign[:, None] * (Z @ beta), -np.inf)
        top = eta.max(1)
        return w @ (eta[ix, odd] - top - np.log(np.exp(eta - top[:, None]).sum(1)))

    now = loglik(b)
    for _ in range(max_iter):
        P = clogit_probs(S, b)
        mean = np.einsum("es,esp->ep", P, Z)
        g = (w * sign) @ (Z[ix, odd] - mean)
        Zw = Z.reshape(E * 3, p)
        H = (Zw * (P * w[:, None]).reshape(-1, 1)).T @ Zw - (mean * w[:, None]).T @ mean
        step = np.linalg.solve(H + 1e-8 * np.eye(p), g)
        if np.abs(step).max() < tol or abs(g @ step) < 1e-7:
            return b + step
        t = min(1.0, 5.0 / np.abs(step).max())
        while (new := loglik(b + t * step)) < now and t > 1e-6:
            t /= 2
        b, now = b + t * step, new
    raise RuntimeError("conditional logit did not converge")


def fe_stats(entry, X, y):
    """Per-entry cross products after removing the entry mean (entries with >=2 rows)."""
    codes, uniq = pd.factorize(entry)
    n = np.bincount(codes)
    A = np.column_stack([X, y]).astype(float)
    for j in range(A.shape[1]):
        A[:, j] -= (np.bincount(codes, weights=A[:, j]) / n)[codes]
    keep = n >= 2
    E, p = int(keep.sum()), X.shape[1]
    new = (np.cumsum(keep) - 1)[codes]
    rows = keep[codes]
    XX = np.zeros((E, p, p))
    Xy = np.zeros((E, p))
    for i in range(p):
        Xy[:, i] = np.bincount(new[rows], weights=A[rows, i] * A[rows, -1], minlength=E)
        for j in range(i, p):
            XX[:, i, j] = XX[:, j, i] = np.bincount(new[rows], weights=A[rows, i] * A[rows, j], minlength=E)
    return {"XX": XX, "Xy": Xy, "entry": np.asarray(uniq)[keep]}


def fe_fit(F, w=None):
    w = np.ones(len(F["Xy"])) if w is None else w
    return np.linalg.solve(np.einsum("e,eij->ij", w, F["XX"]) + 1e-12 * np.eye(F["Xy"].shape[1]), w @ F["Xy"])


# ---------------------------------------------------------------- bootstrap
def boot_weights(cluster, k, stream):
    """Poisson(1) weight per cluster for replicate k; `cluster` holds integer ids."""
    n = int(cluster.max()) + 1
    return np.random.default_rng([SEED, stream, k]).poisson(1.0, n).astype(float)[cluster]


CLUSTERS = [("lifter", 1), ("meet", 2)]


def interval(reps):
    """reps: {cluster name: array (B, ...)}. Returns lo, hi, cluster of the wider 95 % percentile interval."""
    q = {k: np.nanpercentile(np.asarray(v, float), [2.5, 97.5], axis=0) for k, v in reps.items()}
    a, b = q["lifter"], q["meet"]
    use_b = (b[1] - b[0]) > (a[1] - a[0])
    lo, hi = np.where(use_b, b[0], a[0]), np.where(use_b, b[1], a[1])
    if lo.ndim == 0:
        return float(lo), float(hi), "meet" if use_b else "lifter"
    return lo, hi, ("meet" if use_b.item() else "lifter") if use_b.size == 1 else None


# ---------------------------------------------------------------- the line
def safe_line(p, G, w, support):
    """Upper end of the safe zone on GRID. Returns (U or None, zone or None, reason)."""
    if not support.any():
        return None, None, "no_support"
    V = (1 - p) * (1 + w * G)
    top = int(np.argmax(np.where(support, V, -np.inf)))
    near = support & (V >= V[top] - MARGIN)
    lo = hi = top
    while lo > 0 and near[lo - 1]:
        lo -= 1
    while hi < len(GRID) - 1 and near[hi + 1]:
        hi += 1
    zone = [float(GRID[lo]), float(GRID[hi])]
    if hi == len(GRID) - 1:
        return None, zone, "flat"
    if not support[hi + 1] and V[hi + 1] >= V[top] - MARGIN:
        return None, zone, "edge"  # the zone stops because the data stop, not because V drops
    return float(GRID[hi]), zone, "ok"


def stratum_curves(p0, f, h):
    """p(r) and G(r) on GRID from spline coefficients f (log-odds) and h (gain)."""
    B = rcs(GRID, KNOTS) - rcs([R0], KNOTS)
    return expit(math.log(p0 / (1 - p0)) + B @ f), B @ h


# ---------------------------------------------------------------- analysis helpers shared by 03, 05, 06
def within_matrix(v, shape="linear"):
    """Same-day regressors: r (per 0.05, common spline or spline by lift), lift intercepts, two lift-level controls."""
    lift = v.lift.to_numpy()
    if shape == "linear":
        head = v.r.to_numpy()[:, None] / 0.05
    elif shape == "spline":
        head = rcs(v.r, KNOTS)
    else:
        s = rcs(v.r, KNOTS)
        head = np.column_stack([s * (lift == k)[:, None] for k in range(3)])
    return np.column_stack([head, lift == 1, lift == 2, v.lom, np.log1p(v.pb_age)]).astype(float)


def same_day_sets(v, shape="linear", bomb="bomb"):
    return clogit_sets(v.entry.to_numpy(), v.lift.to_numpy(), v[bomb].to_numpy().astype(float), within_matrix(v, shape))


def gain_stats(v, shape="linear"):
    g = v[v.g.notna()]
    return fe_stats(g.entry.to_numpy(), within_matrix(g, shape), g.g.to_numpy())


def entry_clusters(v, entries):
    """lifter / meet id (dense) for each listed entry."""
    one = v.drop_duplicates("entry").set_index("entry")
    return {c: pd.factorize(one.loc[entries, c])[0] for c, _ in CLUSTERS}


def bootstrap(fit, clusters, B, offset=0):
    """fit(weights) -> vector. clusters: {name: ids}. Returns {name: (B, ...) array}."""
    return {name: np.array([fit(boot_weights(clusters[name], k, stream * 10 + offset)) for k in range(B)])
            for name, stream in CLUSTERS}


def change_pairs(rows):
    """Valid lift-rows with the same lift's row from the lifter's previous entry (strictly earlier date)."""
    e = rows.drop_duplicates("entry")[["entry", "lifter", "equipment", "date"]]
    days = e.sort_values(["lifter", "equipment", "date", "entry"]).drop_duplicates(
        ["lifter", "equipment", "date"], keep="last")
    days = days.assign(prev=days.groupby(["lifter", "equipment"]).entry.shift())
    e = e.merge(days[["lifter", "equipment", "date", "prev"]], on=["lifter", "equipment", "date"], how="left")
    v = valid(rows)
    p = v[["entry", "lift", "r", "bomb"]].rename(columns={"entry": "prev", "r": "r_prev", "bomb": "bomb_prev"})
    out = v.merge(e[["entry", "prev"]], on="entry").dropna(subset=["prev"]).astype({"prev": "int64"})
    return out.merge(p, on=["prev", "lift"])


def change_matrix(c):
    cell = c.lift.to_numpy() * 2 + (c.sex.to_numpy() == "M")
    return np.column_stack([(c.r - c.r_prev) / 0.05, np.eye(6)[cell]]).astype(float)


def change_check(c, B=1000):
    """Design 4-2: bomb ~ change in r + lift x sex, among lift-rows whose previous one did not bomb."""
    c = c[~c.bomb_prev.astype(bool)]
    X, y = change_matrix(c), c.bomb.to_numpy(float)
    b = newton_logit(X, y)
    cl = {n: pd.factorize(c[n])[0] for n, _ in CLUSTERS}
    lo, hi, _ = interval(bootstrap(lambda w: newton_logit(X, y, w, b)[:1], cl, B, offset=3))
    return {"or": math.exp(b[0]), "lo": math.exp(lo[0]), "hi": math.exp(hi[0]), "n": len(c), "events": int(y.sum())}


def day_or(v, B=1000, bomb="bomb"):
    """Design 4-1 linear model: odds ratio per +5 points of r."""
    S = same_day_sets(v, bomb=bomb)
    b = clogit_fit(S)
    lo, hi, cluster = interval(bootstrap(lambda w: clogit_fit(S, w, b)[:1], entry_clusters(v, S["entry"]), B))
    return {"or": math.exp(b[0]), "lo": math.exp(lo[0]), "hi": math.exp(hi[0]), "n": len(S["s"]),
            "beta": float(b[0]), "cluster": cluster}
