#!/usr/bin/env bash
# Create the virtual environment with Tessera (the pinned submodule) and Mason.
set -e

git submodule update --init
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r tessera/requirements.txt
# Editable installs: code changes in either repo apply with no reinstall
.venv/bin/pip install --quiet -e tessera -e .

echo "Setup done."
