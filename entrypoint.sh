#!/bin/sh
set -e

# Note: this container does NOT run its own mosquitto broker. In the deployed
# compose stack (docker-compose.prod.yml) mosquitto runs as a dedicated
# service; this container uses network_mode: host and connects to it via
# localhost:1883. A second broker started here would race the dedicated one
# for host port 1883 (whichever lost would silently exit because it was
# backgrounded with `&`) and, when it won, would have no bridge to the
# remote broker.

# Start lightweight redirect server on port 80 -> 8000 in the background
echo "Starting HTTP redirect server on port 80 (-> 8000)..."
python3 /app/redirect_server.py &
REDIR_PID=$!

# Run Django migrations
echo "Running Django migrations..."
python3 manage.py migrate --noinput

# Ensure the shared login account exists (and its password matches the env).
# The SQLite DB lives in DJANGO_DATA_DIR; without a mounted data dir it is lost
# on container recreation, so the account is (re-)seeded on every boot.
# Credentials are overridable via env; defaults are robot/test.
echo "Ensuring web login user..."
python3 manage.py shell -c "
import os
from django.contrib.auth import get_user_model
U = get_user_model()
name = os.environ.get('CONFIG_WEB_USER', 'robot')
pw = os.environ.get('CONFIG_WEB_PASSWORD', 'test')
u, _ = U.objects.get_or_create(username=name)
u.set_password(pw); u.is_active = True; u.is_staff = True; u.is_superuser = True; u.save()
print('ensured web login user:', name)
"

if [ -z "${CONFIG_WEB_PASSWORD:-}" ] || [ "${CONFIG_WEB_PASSWORD}" = "test" ]; then
    echo "WARNING: web login uses the default password - set CONFIG_WEB_PASSWORD in the deployment." >&2
fi

# Start Django with gunicorn in the foreground.
# - ONE worker: the MQTT client, the SSE subscriber registry and the live robot
#   state are in-process globals; several workers would each hold their own.
# - gthread: every open SSE stream (dashboard tab, log viewer) occupies one
#   thread for as long as it is open, so allow plenty of them.
echo "Starting Django (gunicorn)..."
exec gunicorn django_project.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 1 --worker-class gthread --threads "${WEB_THREADS:-32}" \
    --graceful-timeout 5 \
    --log-level "$(echo "${LOG_LEVEL:-INFO}" | tr 'A-Z' 'a-z')"
