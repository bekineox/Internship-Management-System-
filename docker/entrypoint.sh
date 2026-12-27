#!/bin/sh
# Production container entrypoint.
#
# The custom user model migration (accounts.0001) exists since Milestone 2, so it is now
# safe to apply migrations automatically before starting the server.
set -eu

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
