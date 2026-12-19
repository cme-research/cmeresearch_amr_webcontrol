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

# Create the shared web login if there is none yet. Only with the password
# from CONFIG_WEB_PASSWORD (deploy.sh in cmexa_install generates it); there is
# no built-in password and an existing user's password is never changed here.
# Logs an ERROR if no login could be created, but the webapp still starts.
echo "Checking web login user..."
python3 manage.py ensure_web_login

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
