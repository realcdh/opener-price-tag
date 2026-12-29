"""Lock code, design and train outputs before the hold-out period is opened (design section 8)."""
from datetime import datetime, timezone

import lib

PATH = lib.OUT / "freeze.json"


def current_hashes():
    files = sorted(lib.CODE.glob("*.py")) + sorted(lib.CODE.glob("tests/*.py"))
    files += [lib.CODE / "run_all.sh", lib.CODE / "requirements.txt", lib.ROOT / "설계.md",
              lib.OUT / "train.json", lib.OUT / "within.json"]
    return {f.relative_to(lib.ROOT).as_posix(): lib.sha256(f) for f in files}


def main():
    if PATH.exists():
        raise SystemExit("freeze.json already exists; not overwriting")
    train, within = lib.read_json(lib.OUT / "train.json"), lib.read_json(lib.OUT / "within.json")
    lib.write_json(PATH, {
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "knots": lib.KNOTS,
        "grid": lib.GRID.tolist(), "coef_M": {eq: train[eq]["coef"]["M"] for eq in lib.EQUIPMENT},
        "lines": {f"{s['equipment']}|{s['sex']}|{s['lift']}": s["line"] for eq in lib.EQUIPMENT for s in within[eq]["strata"]},
        "sha256": current_hashes()}, rounded=False)
    print("frozen")


if __name__ == "__main__":
    main()
