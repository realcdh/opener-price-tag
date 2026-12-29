"""Aggregate-only JSON for the static app (design section 9) and the pre-registered verdicts (section 7)."""
import lib

CELL_KEYS = ["p", "p_lo", "p_hi", "gain", "gain_lo", "gain_hi", "v", "observed_train", "p_same_day",
             "opener_is_final_best"]


def verdicts(within, hold):
    raw = hold["Raw"]
    m = next(x for x in raw["metrics"] if x["model"] == "M")
    d = raw["delta_M_vs_B2"]
    beats = d["value"] < 0 and d["hi"] < 0
    calibrated = 0.80 <= m["obs_exp"] <= 1.25 and 0.7 <= m["cal_slope"] <= 1.3
    h1 = "fail" if not beats else ("pass" if calibrated else "partial")
    tr = within["Raw"]["within_day"]
    # the change check must point the same way in both periods (stricter reading, see deviations.md)
    h2 = (tr["or"] >= 1.10 and tr["lo"] > 1.00 and raw["within_day"]["or"] > 1.00
          and within["Raw"]["change_check"]["or"] > 1.00 and raw["change_check"]["or"] > 1.00)
    return h1, "pass" if h2 else "fail"


def curves(within, h2):
    strata = []
    for eq in lib.EQUIPMENT:
        for s in within[eq]["strata"]:
            line = dict(s["line"])
            if h2 == "fail":
                line.update(value=None, reason="H2_failed")
            price = dict(s["price_95_to_100"])
            if not price.pop("supported"):
                price = {k: None for k in price}
            grid = [{**c, **({k: None for k in CELL_KEYS} if c["n_train"] < 200 else {})} for c in s["grid"]]
            if any(c["n_train"] < 200 for c in s["grid"]):  # small cells hide their counts too
                grid = [{**c, "n_train": None, "events_near": None} if c["n_train"] < 200 else c for c in grid]
            strata.append({"equipment": s["equipment"], "sex": s["sex"], "lift": s["lift"],
                           "share_of_total": s["share_of_total"], "line": line, "safe_zone": s["safe_zone"],
                           "price_95_to_100": price, "grid": grid})
    return {"strata": strata}


def main():
    within = lib.read_json(lib.OUT / "within.json")
    hold = lib.read_json(lib.OUT / "holdout_eval.json")
    manifest = lib.read_json(lib.OUT / "data_manifest.json")
    h1, h2 = verdicts(within, hold)
    rows = lib.load(equipment="Raw")
    period = {}
    for name, (a, b) in (("train", lib.TRAIN), ("holdout", lib.HOLDOUT)):
        v = lib.valid(rows[rows.date.between(a, b)])
        period[name] = {"from": a, "to": b, "entries": int(v.entry.nunique()), "lifters": int(v.lifter.nunique()),
                        "lift_rows": len(v), "events": int(v.bomb.sum())}
    period["holdout"]["runs"] = hold["runs"]
    gain = within["Raw"]["gain_per_5pt"]
    c = within["controls"]
    lib.write_json(lib.APP / "meta.json", {
        "schema_version": "1.0", "data_version": manifest["version"], "csv_sha256": manifest["csv_sha256"],
        "pinned": manifest["pinned"], "equipment_of_counts": "Raw", **period,
        "verdict": {"H1": h1, "H2": h2, "H3": {"gain_per_5pt": gain["value"], "lo": gain["lo"], "hi": gain["hi"]}},
        "controls": {"N1": {"ratio": c["N1"]["ratio"], "pass": c["N1"]["pass"]},
                     "N2": {"ratio": c["N2"]["ratio"], "pass": c["N2"]["pass"]},
                     "N3": {"mean_beta": c["N3"]["mean_beta"], "pass": c["N3"]["pass"]}},
        "attribution": lib.ATTRIBUTION})
    lib.write_json(lib.APP / "curves.json", curves(within, h2))
    raw = hold["Raw"]
    strip = lambda x, keys: {k: x[k] for k in keys}
    lib.write_json(lib.APP / "holdout.json", {
        "metrics": raw["metrics"], "delta_M_vs_B2": raw["delta_M_vs_B2"], "calibration": raw["calibration"],
        "bands": [b for eq in lib.EQUIPMENT for b in hold[eq]["bands"]],
        "line_split": [] if h2 == "fail" else [b for eq in lib.EQUIPMENT for b in hold[eq]["line_split"]],
        "within_day": {"train": strip(within["Raw"]["within_day"], ["or", "lo", "hi", "n"]),
                       "holdout": strip(raw["within_day"], ["or", "lo", "hi", "n"])},
        "change_check": {"train": strip(within["Raw"]["change_check"], ["or", "lo", "hi"]),
                         "holdout": strip(raw["change_check"], ["or", "lo", "hi"])}})
    lib.write_json(lib.APP / "rescue.json", within["rescue"])
    lib.write_json(lib.APP / "sensitivity.json", lib.read_json(lib.OUT / "sensitivity_eval.json"))
    lib.write_json(lib.APP / "flow.json", lib.read_json(lib.OUT / "flow.json"))
    size = sum(f.stat().st_size for f in lib.APP.glob("*.json"))
    if size > 300_000:
        raise SystemExit(f"app JSON is {size} bytes, over 300 KB")
    print("H1", h1, "H2", h2, "H3", gain, "app bytes", size)


if __name__ == "__main__":
    with lib.timed("07_export"):
        main()
