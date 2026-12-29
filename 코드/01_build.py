"""Sample construction (design section 2). Writes lift-rows to .cache/ and aggregate counts to flow.json."""
import zipfile

import numpy as np
import pandas as pd

import lib

ATT = [f"{l}{i}Kg" for l in lib.LIFTS for i in (1, 2, 3)]
BEST = [f"Best3{l}Kg" for l in lib.LIFTS]
APPEAR = ["Name", "Date", "MeetName", "Federation", "Equipment"]
USE = APPEAR + ["Sex", "Event", "Age", "BodyweightKg", "Place", "Sanctioned", "TotalKg"] + ATT + BEST
# design section 2 check values: Raw train, after steps 2 and 4, before steps 5, 6 and the contradiction filter
EXPECT = {("Raw", "train"): (377_705, (220_885, 226_372, 222_154), (2_069, 1_850, 1_098)),
          ("Single-ply", "train"): (69_858, (44_824, 46_619, 44_472), (1_609, 1_333, 292)),
          ("Raw", "holdout"): (115_941, (77_426, 78_707, 77_531), None)}


def read_csv():
    m = lib.read_json(lib.OUT / "data_manifest.json")
    with zipfile.ZipFile(lib.RAW / m["file"]) as z, z.open(m["csv_name"]) as f:
        d = pd.read_csv(f, usecols=USE, low_memory=False, dtype={"Place": str, "Name": str, "MeetName": str})
    d = d[d.Date <= lib.LAST_DATE]
    return d


def history(d, window):
    """For every row of d: facts from earlier days of the same Name+Equipment (same day never used)."""
    key = d.groupby(["Name", "Equipment"], sort=False, dropna=False).ngroup().to_numpy()
    day = d.Date.to_numpy().astype("datetime64[D]").astype(np.int64)
    best = d[BEST].where(d[BEST] > 0)
    bombed = np.any([(d[[f"{l}{i}Kg" for i in (1, 2, 3)]] < 0).all(axis=1) for l in lib.LIFTS], axis=0)
    t = pd.DataFrame({"k": key, "day": day, "n": 1, "bomb": bombed}).join(best.reset_index(drop=True))
    t = t.groupby(["k", "day"], sort=True, as_index=False).agg(
        n=("n", "sum"), bomb=("bomb", "max"), **{c: (c, "max") for c in BEST})
    base = t.k.to_numpy() * 200_000 + 100_000  # offset keeps pre-1970 days inside the lifter's block
    comp = base + t.day.to_numpy()
    start = np.maximum(np.searchsorted(comp, comp - window, side="left"),
                       np.searchsorted(comp, base - 100_000, side="left"))
    size = np.arange(len(t)) - start  # number of earlier days inside the window
    has = size > 0
    owner = np.repeat(np.arange(len(t)), size)
    offsets = np.cumsum(size) - size
    prior = np.arange(size.sum()) - offsets[owner] + start[owner]
    at = offsets[has]
    out = pd.DataFrame({"k": t.k, "day": t.day})
    n_cum = np.concatenate([[0], np.cumsum(t.n.to_numpy())])
    out["n_prior"] = n_cum[np.arange(len(t))] - n_cum[start]
    pd_day = t.day.to_numpy()[prior]
    any_bomb = np.zeros(len(t), bool)
    any_bomb[has] = np.maximum.reduceat(t.bomb.to_numpy()[prior], at)
    out["prior_bomb"] = any_bomb
    same = t.k.eq(t.k.shift())
    out["gap"] = (t.day - t.day.shift()).where(same)
    for i, c in enumerate(BEST):
        v = np.nan_to_num(t[c].to_numpy()[prior], nan=-1.0)
        top = np.full(len(t), -1.0)
        top[has] = np.maximum.reduceat(v, at)
        when = np.full(len(t), -1)
        # ties: the most recent day that reached the best
        when[has] = np.maximum.reduceat(np.where(v == top[owner], pd_day, -1), at)
        ok = top > 0
        out[f"pb{i}"] = np.where(ok, top, np.nan)
        out[f"pbage{i}"] = np.where(ok, t.day.to_numpy() - when, np.nan)
    rows = pd.DataFrame({"k": key, "day": day}).merge(out, on=["k", "day"], how="left")
    return rows


def last_open_missed(d, analysis, lift):
    """Was the opener missed at the lifter's latest earlier appearance that recorded this opener?"""
    col = f"{lib.LIFTS[lift]}1Kg"
    h = d.loc[d[col].notna(), ["Name", "Equipment", "Date", col]]
    h = (h.assign(miss=(h[col] < 0).astype(float)).groupby(["Name", "Equipment", "Date"], as_index=False).miss.max()
         .sort_values("Date"))
    q = analysis[["Name", "Equipment", "Date"]].assign(i=np.arange(len(analysis))).sort_values("Date")
    m = pd.merge_asof(q, h, on="Date", by=["Name", "Equipment"], allow_exact_matches=False)
    return m.sort_values("i").miss.to_numpy()


def clean_rows(d):
    """Steps 1 and 2. DQ and G places stay in: dropping them would drop the events."""
    d = d[(d.Sanctioned == "Yes") & d.Equipment.isin(lib.EQUIPMENT) & d.Sex.isin(lib.SEXES) & ~d.Place.isin(["NS", "DD"])]
    n1 = len(d)
    return d.drop_duplicates(APPEAR + ["Event"] + ATT + BEST).reset_index(drop=True), n1


def build(d):
    flow = {"csv_rows": len(d)}
    d, flow["step1_filtered"] = clean_rows(d)
    flow["step2_deduplicated"] = len(d)
    d["Date"] = pd.to_datetime(d.Date).astype("datetime64[ns]")

    h730 = history(d, 730)
    h365 = history(d, 365)
    hall = history(d, 10**6)

    mask = (d.Event == "SBD") & (d.Date >= "2012-01-01") & d[ATT].notna().any(axis=1)
    a = d[mask].copy()
    idx = np.flatnonzero(mask.to_numpy())
    flow["step4_analysis_entries"] = len(a)
    for l in range(3):
        a[f"lom{l}"] = last_open_missed(d, a, l)

    # ---- check values before steps 5/6
    checks = {}
    for (eq, period), (n_entry, n_valid, n_bomb) in EXPECT.items():
        lo, hi = lib.TRAIN if period == "train" else lib.HOLDOUT
        sel = ((a.Equipment == eq) & a.Date.between(lo, hi)).to_numpy()
        got = {"entries": [int(sel.sum()), n_entry]}
        for l, name in enumerate(lib.LIFTS):
            ok = sel & a[f"{name}1Kg"].notna().to_numpy() & ~np.isnan(h730[f"pb{l}"].to_numpy()[idx])
            got[f"valid_{name}"] = [int(ok.sum()), n_valid[l]]
            if n_bomb:  # never counted for the hold-out period
                miss = (a[[f"{name}{i}Kg" for i in (1, 2, 3)]] < 0).all(axis=1).to_numpy()
                got[f"bomb_{name}"] = [int((ok & miss).sum()), n_bomb[l]]
        checks[f"{eq}_{period}"] = got
    flow["check_values_got_vs_design"] = checks
    bad = [(k, n, v) for k, g in checks.items() for n, v in g.items() if abs(v[0] - v[1]) > 0.005 * v[1]]
    lib.write_json(lib.OUT / "flow.json", flow, rounded=False)
    if bad:
        raise SystemExit(f"check values off by more than 0.5 %: {bad}")

    # ---- step 5: conflicting duplicates of one appearance
    sig = pd.util.hash_pandas_object(a[ATT].fillna(0.0), index=False)
    conflict = (a.assign(sig=sig).groupby(APPEAR, dropna=False).sig.transform("nunique") > 1).to_numpy()
    dup = a.duplicated(APPEAR).to_numpy()
    keep = ~conflict & ~dup
    flow["step5_conflicting_dropped"] = int(conflict.sum())
    flow["step5_same_attempts_extra_rows_dropped"] = int((~conflict & dup).sum())
    a, idx = a[keep].reset_index(drop=True), idx[keep]
    flow["step5_entries"] = len(a)

    a["entry"] = np.arange(len(a))
    a["lifter"] = pd.factorize(a.Name, use_na_sentinel=False)[0]
    a["meet"] = a.groupby(["Date", "Federation", "MeetName"], sort=False, dropna=False).ngroup()
    pbs = np.column_stack([h730[f"pb{l}"].to_numpy()[idx] for l in range(3)])
    pbsum = pbs.sum(1)

    parts = []
    for l, name in enumerate(lib.LIFTS):
        x = a[[f"{name}{i}Kg" for i in (1, 2, 3)]].to_numpy(float)
        neg = x < 0
        rec = ~np.isnan(x)
        ok = np.where(x > 0, x, -np.inf).max(1)
        r = pd.DataFrame({
            "entry": a.entry, "lifter": a.lifter, "meet": a.meet, "date": a.Date, "equipment": a.Equipment,
            "sex": a.Sex, "lift": l, "usapl": a.Federation == "USAPL",
            "a1": x[:, 0], "a2": x[:, 1], "a3": x[:, 2],
            "bomb": neg.all(1), "bomb_wide": (neg | ~rec).all(1) & rec.any(1),
            "contra": neg.all(1) & a.TotalKg.notna().to_numpy(),
            "best": np.where(np.isfinite(ok), ok, np.nan),
            "pb": h730[f"pb{l}"].to_numpy()[idx], "pb_age": h730[f"pbage{l}"].to_numpy()[idx],
            "pb365": h365[f"pb{l}"].to_numpy()[idx], "pb_age365": h365[f"pbage{l}"].to_numpy()[idx],
            "pball": hall[f"pb{l}"].to_numpy()[idx], "pb_ageall": hall[f"pbage{l}"].to_numpy()[idx],
            "gap": h730.gap.to_numpy()[idx], "n_prior": h730.n_prior.to_numpy()[idx],
            "prior_bomb": h730.prior_bomb.to_numpy()[idx],
            "lom": a[f"lom{l}"].fillna(0.0), "lom_na": a[f"lom{l}"].isna(),
            "age": a.Age, "bw": a.BodyweightKg.where(a.BodyweightKg > 0),
            "pbsum": pbsum, "share": pbs[:, l] / pbsum,
            "all3open": a[[f"{n}1Kg" for n in lib.LIFTS]].notna().all(axis=1),
        })
        parts.append(r[rec[:, 0]])
    rows = pd.concat(parts, ignore_index=True)
    for suffix in ("", "365", "all"):
        rows["r" + suffix] = rows.a1.abs() / rows["pb" + suffix]
    rows["g"] = rows.best / rows.pb
    rows = rows.sort_values(["entry", "lift"]).reset_index(drop=True)

    v = lib.valid(rows)
    flow["step6_lift_rows"] = {eq: int((v.equipment == eq).sum()) for eq in lib.EQUIPMENT}
    tr = rows[rows.date.between(*lib.TRAIN)]
    flow["train_contradiction_rows_dropped"] = {eq: int((tr.contra & tr.pb.notna() & (tr.equipment == eq)).sum())
                                                for eq in lib.EQUIPMENT}
    flow["train_bomb_rate_with_vs_without_history"] = {
        eq: {"with": float(t[t.pb.notna()].bomb.mean()), "with_n": int(t.pb.notna().sum()),
             "without": float(t[t.pb.isna()].bomb.mean()), "without_n": int(t.pb.isna().sum())}
        for eq in lib.EQUIPMENT for t in [tr[~tr.contra & (tr.equipment == eq)]]}
    # events missed by an (incorrect) "all three openers recorded" filter
    vt = lib.valid(tr)
    flow["train_events_lost_by_all_three_openers_filter"] = {
        eq: {"events_all": int(t.bomb.sum()), "events_filtered": int(t[t.all3open].bomb.sum())}
        for eq in lib.EQUIPMENT for t in [vt[vt.equipment == eq]]}
    return rows, flow


def main():
    rows, flow = build(read_csv())
    lib.CACHE.mkdir(exist_ok=True)
    rows.to_pickle(lib.CACHE / "rows.pkl")
    lib.write_json(lib.OUT / "flow.json", flow, rounded=False)
    print({k: v for k, v in flow.items() if k.startswith("step")})


if __name__ == "__main__":
    with lib.timed("01_build"):
        main()
