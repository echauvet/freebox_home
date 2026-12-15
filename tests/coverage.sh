#!/bin/sh
# Coverage of both test suites (run from a virtualenv with
# pytest-homeassistant-custom-component installed, see CONTRIBUTING.md).
# Fails below 100 % (Home Assistant requires 95 %; this integration keeps 100 %).
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export COVERAGE_FILE="$ROOT/.coverage"
OPTS="--cov=$ROOT --cov-config=$ROOT/.coveragerc"
rm -f "$COVERAGE_FILE"
(cd "$ROOT/tests" && python -m pytest -q -p no:homeassistant $OPTS --cov-report=)
(cd "$ROOT/tests/ha" && python -m pytest -q $OPTS --cov-append --cov-report=term \
    --cov-fail-under=100 "$@")
