#!/bin/sh
# Production container entrypoint.
#
# Milestone 1 deliberately does NOT run `migrate` here: no project migrations exist yet
# and migrating built-in auth tables before the custom user model exists would break the
# swap. Milestone 2 adds `python manage.py migrate --noinput` once accounts.0001 exists.
set -eu

# Collect Django/admin static files for WhiteNoise. The built React app is already
# present in /app/frontend_dist and is served via WHITENOISE_ROOT.
python manage.py collectstatic --noinput

exec "$@"
