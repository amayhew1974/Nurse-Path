#!/bin/bash
# Double-click to start Data Analyzer on macOS (or run it from a terminal on Linux).
# The first run sets up a private Python environment (takes a minute); later runs start straight away.
cd "$(dirname "$0")" || exit 1
if [ ! -x ".venv/bin/python" ]; then
  echo "Setting up Data Analyzer for the first time..."
  python3 -m venv .venv || { echo "Python 3.11 or newer is needed: https://www.python.org/downloads/"; read -r; exit 1; }
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || { echo "Install failed."; read -r; exit 1; }
fi
exec .venv/bin/python -m analyzer
