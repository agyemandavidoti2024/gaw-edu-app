#!/usr/bin/env bash
# Render build step: install packages, collect static files, set up the
# database and load the initial Basic 1 to SHS 3 sample structure.
# seed_initial_data is safe to run again (it does not duplicate records),
# but after the first successful deploy you may remove that line so
# deleted sample records are not recreated on future deploys.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate
# Seed sample data only when explicitly requested (first deploy).
# Re-seeding on every deploy would recreate sample accounts with
# known passwords if the school deleted them.
if [ "$SEED_INITIAL_DATA" = "true" ]; then
  python manage.py seed_initial_data
fi
