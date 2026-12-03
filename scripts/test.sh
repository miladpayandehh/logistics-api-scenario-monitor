#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python -m unittest discover -s tests -v
python -m compileall -q monitor
node --check web/app.js
sh -n deploy/run-worker.sh
