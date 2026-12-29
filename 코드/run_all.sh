#!/bin/sh
# Rebuild everything. First run evaluates the hold-out period once.
# Later runs need: sh run_all.sh --rerun "<reason>"  (logged in holdout_log.jsonl)
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY 00_download.py
$PY 01_build.py
$PY -m pytest -q -p no:cacheprovider tests/test_unit.py
$PY 02_train.py
$PY 03_within.py
[ -f ../산출물/freeze.json ] || $PY 04_freeze.py
$PY 05_holdout.py "$@"
$PY 06_sensitivity.py
$PY 07_export.py
$PY -m pytest -q -p no:cacheprovider tests
