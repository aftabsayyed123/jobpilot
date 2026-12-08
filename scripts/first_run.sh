#!/usr/bin/env bash
# JobPilot first run: sets up Python, runs the tests and a free test search.
# Usage (from the jobpilot folder):  bash scripts/first_run.sh
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p output

echo "== 1/4 Creating virtual environment"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate

echo "== 2/4 Installing packages"
pip install -q --upgrade pip
pip install -q -r requirements.txt

echo "== 3/4 Running tests"
pytest -q

echo "== 4/4 Test search (no AI, no sheet, costs nothing)"
python -m jobpilot.main --dry-run 2>&1 | tee output/dry_run.txt

echo
echo "Done. Results saved to output/dry_run.txt"
