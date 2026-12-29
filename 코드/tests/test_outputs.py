import json
import re

import pytest

import lib

APP = ["meta", "curves", "holdout", "rescue", "sensitivity", "flow"]
needs_app = pytest.mark.skipif(not (lib.APP / "meta.json").exists(), reason="run 07_export.py first")


@needs_app
def test_schema():
    j = {n: lib.read_json(lib.APP / f"{n}.json") for n in APP}
    assert {"schema_version", "data_version", "csv_sha256", "pinned", "train", "holdout", "verdict", "controls",
            "attribution"} <= set(j["meta"])
    assert {"entries", "lifters", "lift_rows", "events", "runs"} <= set(j["meta"]["holdout"])
    assert len(j["curves"]["strata"]) == 12
    for s in j["curves"]["strata"]:
        assert {"equipment", "sex", "lift", "share_of_total", "line", "safe_zone", "price_95_to_100", "grid"} <= set(s)
        assert len(s["grid"]) == 31
        assert {"r", "support", "n_train", "events_near", "p", "p_lo", "p_hi", "gain", "gain_lo", "gain_hi", "v",
                "observed_train"} <= set(s["grid"][0])
    assert [m["model"] for m in j["holdout"]["metrics"]] == ["B0", "B1", "B2", "M", "C"]
    assert {"delta_M_vs_B2", "calibration", "bands", "within_day", "change_check"} <= set(j["holdout"])
    assert {"lift", "n_repeat", "n_increase", "fail_repeat", "fail_increase", "risk_diff", "lo", "hi"} <= set(j["rescue"][0])
    assert {"name", "or", "lo", "hi", "line_raw_m_squat", "n"} <= set(j["sensitivity"][0])
    assert sum((lib.APP / f"{n}.json").stat().st_size for n in APP) <= 300_000


def strings(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)
    elif isinstance(o, str):
        yield o


@needs_app
def test_no_athlete_or_meet_names_in_outputs():
    """Compared against the raw export: no output string equals, or contains, a lifter or meet name."""
    import importlib
    d = importlib.import_module("01_build").read_csv()
    names = set(d.Name.dropna()) | set(d.MeetName.dropna())
    long_names = [n for n in set(d.Name.dropna()) if len(n) >= 8 and " " in n]
    found = set()
    for f in lib.OUT.rglob("*"):
        if f.is_file():
            text = f.read_text(encoding="utf-8")
            values = set()
            for line in (text.splitlines() if f.suffix == ".jsonl" else [text]):
                values |= set(strings(json.loads(line))) if f.suffix.startswith(".json") else set(re.split(r"[,\n]", line))
            found |= (values - set(lib.LIFTS) - set(lib.SEXES) - set(lib.EQUIPMENT)) & names
            found |= {n for v in values if len(v) > 8 for n in long_names if n in v}
    assert not found


def test_claims():
    banned = re.compile(r"\b(first(?![- ]attempt)|novel|nobody|never been|unique)\b|처음|최초", re.IGNORECASE)
    targets = [lib.ROOT / "README.md"]
    targets += [f for f in (lib.ROOT / "web").rglob("*") if f.suffix in {".html", ".js", ".json", ".md", ".css"}]
    hits = []
    for f in targets:
        if f.exists():
            text = f.read_text(encoding="utf-8")
            if f.suffix == ".js":  # identifiers are exempt: only quoted strings count
                text = " ".join(m[1] for m in re.findall(r"([\"'`])((?:(?!\1).)*)\1", text))
            hits += [(f.name, m.group(0)) for m in banned.finditer(text)]
    assert not hits
