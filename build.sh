#!/usr/bin/env bash

# Stop deployment immediately if any command fails.
set -o errexit

# Install application dependencies.
python -m pip install -r requirements.txt

# Collect and prepare static files.
python manage.py collectstatic --no-input
