"""Get the pinned OpenPowerlifting IPF export and write data_manifest.json."""
import argparse
import hashlib
import io
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import lib


def inspect(path):
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise SystemExit("zip is corrupt")
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        digest, rows, last = hashlib.sha256(), 0, ""
        with z.open(name) as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        with z.open(name) as f:
            import csv
            reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8"))
            header = next(reader)
            i = header.index("Date")
            for row in reader:
                rows += 1
                last = max(last, row[i])
    return {"csv_name": name, "csv_sha256": digest.hexdigest(), "rows": rows, "columns": len(header), "last_date": last}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(lib.RAW))
    ap.add_argument("--zip", help="already downloaded zip")
    ap.add_argument("--allow-newer", action="store_true")
    a = ap.parse_args()
    dest = Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / lib.ZIP_NAME
    with tempfile.TemporaryDirectory() as tmp:
        if a.zip:
            source = Path(a.zip)
        elif target.exists():
            source = target
        else:
            source = Path(tmp) / "download.zip"
            urllib.request.urlretrieve(lib.URL, source)
        info = inspect(source)
        zsha = lib.sha256(source)
        pinned = zsha == lib.ZIP_SHA and info["csv_sha256"] == lib.CSV_SHA and info["rows"] == lib.N_ROWS
        if not pinned:
            if not a.allow_newer:
                raise SystemExit(f"checksum differs from the pinned {lib.DATA_VERSION} (zip {zsha}). "
                                 "Re-run with --allow-newer to cut at " + lib.LAST_DATE + ".")
            target = dest / f"openipf-latest-{zsha[:8]}.zip"
            print("Using a newer export cut at", lib.LAST_DATE, "- retroactive corrections can shift numbers slightly.")
        if source.resolve() != target.resolve():
            if target.exists() and (source.stat().st_size < target.stat().st_size or info["rows"] < inspect(target)["rows"]):
                raise SystemExit("new file is smaller than the existing one; not overwriting")
            shutil.copy2(source, target)
    lib.write_json(lib.OUT / "data_manifest.json", {
        "url": lib.URL, "file": target.name, "pinned": pinned,
        "received_utc": datetime.fromtimestamp(target.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
        "version": lib.DATA_VERSION if pinned else target.stem, "zip_sha256": zsha, "zip_bytes": target.stat().st_size,
        **info, "date_cut": lib.LAST_DATE, "license": "Public domain (LICENSE.txt in the export). " + lib.ATTRIBUTION}, rounded=False)
    print("data ok, pinned:", pinned)


if __name__ == "__main__":
    with lib.timed("00_download"):
        main()
