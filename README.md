# Unico AMR Control (Django + MQTT)

[![Release](https://img.shields.io/github/v/release/cme-research/cmeresearch_amr_webcontrol?label=release)](https://github.com/cme-research/cmeresearch_amr_webcontrol/releases)
[![Docker Build](https://github.com/cme-research/cmeresearch_amr_webcontrol/actions/workflows/docker-build.yml/badge.svg?branch=jazzy)](https://github.com/cme-research/cmeresearch_amr_webcontrol/actions/workflows/docker-build.yml)

A lightweight Django web dashboard to control and monitor an AMR (Autonomous Mobile Robot) via MQTT. It provides:
- Live connection status over Server-Sent Events (SSE)
- Manual movement controls and navigation goals published to MQTT
- A simple 2D map renderer (demo) and pose display
- Power menu to issue Shutdown and Restart commands on the Raspberry Pi host


## Requirements
- Python 3.11+
- pip
- An MQTT broker reachable by the server (e.g., Mosquitto)
- (Optional) Docker

Install Python dependencies:

```
pip install -r requirements.txt
```


## Configuration
The application reads configuration from a single JSON file: app_config.json (nested structure).

You can point to a custom file via environment variable:
- APP_CONFIG_FILE=/path/to/app_config.json

Precedence: APP_CONFIG_FILE > app_config.json (repo root).

Example app_config.json:

```
{
  "mqtt": {
    "broker_url": "localhost",
    "broker_port": 1883,
    "subscribe_topic": "fake_odom"
  },
  "topics": {
    "movement": "amr_control/cmd_vel",
    "move_base_goal": "amr_control/move_base_goal"
  },
  "map": {
    "width": 20,
    "height": 20,
    "resolution": 0.05,
    "origin_x": -10.0,
    "origin_y": -10.0,
    "obstacles": []
  }
}
```

Details:
- mqtt.broker_url: Hostname or IP of your MQTT broker.
- mqtt.broker_port: Port (default 1883).
- mqtt.subscribe_topic: Topic to subscribe for robot state/odometry (default "fake_odom").
- topics.movement: Topic used to publish velocity commands.
- topics.move_base_goal: Topic used to publish navigation goals.
- map: Demo map settings used by the frontend visualizer.

The loader applies sensible defaults if keys are missing or if the config file is not present.


## Running the server (development)
Run database migrations and start Django locally:

```
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

Open http://localhost:8000/ to access the dashboard.

Environment variables:
- DJANGO_SETTINGS_MODULE: Defaults to django_project.settings (already set in manage.py). Override if needed.
- APP_CONFIG_FILE: Path to app_config.json as described above.

Static files: This repo uses Django’s development server for static assets. For production, use a proper static files setup.


## Running with Docker
Build and start:

```
docker build -t unico-amr-control .
docker run --rm -p 8000:8000 \
  -e APP_CONFIG_FILE=/app/app_config.json \
  -v $(pwd)/app_config.json:/app/app_config.json:ro \
  unico-amr-control
```

Notes:
- The Docker image runs database migrations on startup and serves via Django’s development server.
- For production, consider running gunicorn/uvicorn behind a reverse proxy and configure static files properly.
- Web login: the image has no built-in password. On start it creates a
  superuser only if none exists, from `CONFIG_WEB_USER` (default `admin`) and
  `CONFIG_WEB_PASSWORD`; without `CONFIG_WEB_PASSWORD` no login is created and
  an ERROR is logged (the e-stop page still works). An existing user's password
  is never changed on start. Pass `-e CONFIG_WEB_PASSWORD=...` for a local run.
- If you intend to use the Power menu (Shutdown/Restart) to control the host from inside a container, you will need additional privileges and a proper sudoers setup. This is generally not recommended; prefer host-level services.


## Web login on a robot
The login is set by `deploy.sh` in cmexa_install: on the first deploy it
generates a random password into `secrets/webapp.env` in the deploy dir (mode
600, not in git), prints it once, and compose passes it to this container. See
cmexa_install `docs/operations.md`. `deploy.sh --reset-web-password` makes a
new one.

`deploy.sh` then runs `python3 manage.py set_web_password` in the container (the image has no `python`).
The command sets the password of `CONFIG_WEB_USER` from `CONFIG_WEB_PASSWORD`
(at least 12 characters), creates the user as superuser if it is missing, and
disables the old built-in default password of any other user (robots deployed
with images before this change still have it in their database). The
container start logs a WARNING while any user still has that old password.


## No Docker access: cmexa-control
The webapp has no Docker socket, no Docker CLI and no compose. On a robot,
cmexa_install runs `cmexa-control`, the only container with the Docker socket,
and the webapp asks it over a UNIX socket (`CMEXA_CONTROL_SOCKET`, default
`/run/cmexa-control/control.sock`) for a fixed set of actions
(`amr_control/control_client.py`):

| Webapp feature | Action |
|---|---|
| Config page "Apply & restart" | `apply_config`: render robot.yaml, recreate mosquitto + hardware (+ nav if running) |
| Load a map / start a new map | `restart_nav`: render robot.yaml, recreate nav |
| Version badge | `status` of the stack's containers |
| Log viewer | `logs` of the configured container (tail <= 1000) |

Without the socket (local runs, `docker-compose.yml`) Apply and map switching
say they are not available, the version badge shows `unknown` and the log
viewer an error; everything else works. Tests mock the client.


## Power menu (Shutdown/Restart) and sudo configuration
The endpoints POST /shutdown/ and POST /restart/ trigger:
- sudo /sbin/shutdown -h now (shutdown)
- sudo /sbin/shutdown -r now (restart)

To allow the Django process (e.g., running as www-data) to execute shutdown without a password, configure sudoers accordingly on the host:

```
robot ALL=(ALL) NOPASSWD: /sbin/shutdown
robot ALL=(ALL) NOPASSWD: /sbin/reboot
```

Caveats:
- The process must have access to the shutdown binary (usually /sbin/shutdown) and to sudo.
- In containers, host shutdown/restart typically does not work without special privileges (--privileged or equivalent) and is discouraged.


## Running tests
This is a standard Django project. To run the test suite:

```
python manage.py test
```

You can target specific apps:

```
python manage.py test accounts
python manage.py test amr_control
python manage.py test django_project
```

## enable reboot, shutdown via webapp

Add the following to /etc/sudoers

```
sudo visudo
```

```
robot ALL=(ALL) NOPASSWD: /sbin/shutdown
robot ALL=(ALL) NOPASSWD: /sbin/reboot
```

## Autostart reboot_system (MQTT listener) on Raspberry Pi

The reboot listener script will wait for the MQTT broker to become available and will reboot the Pi when it receives a trigger on the configured topic (default: amr_control/system/reboot).

Script path:
- install/bin/reboot_system.py

Run flags (typical):
- --mqtt-listen to run in listener mode
- optional: --mqtt-topic amr_control/system/reboot (defaults to this)
- It reads the broker host/port from app_config.json by default; override with --mqtt-broker/--mqtt-port if needed.

Recommended: systemd service
1) Create a systemd unit file as root:

```
sudo nano /etc/systemd/system/reboot-system-listener.service
```

Paste:
```
[Unit]
Description=AMR MQTT Reboot Listener
Wants=network-online.target
After=network-online.target
# If Mosquitto runs locally and uses a unit name:
# After=mosquitto.service

[Service]
Type=simple
User=pi
Group=pi
WorkingDirectory=/home/pi/cmeresearch_amr_webcontrol
# Point to your Python and repository path:
ExecStart=/usr/bin/python3 /home/pi/cmeresearch_amr_webcontrol/install/bin/reboot_system.py --mqtt-listen
# Environment for config and credentials (adjust as needed):
Environment=APP_CONFIG_FILE=/home/pi/cmeresearch_amr_webcontrol/app_config.json
# Optional auth/TLS (uncomment and set if your broker requires it)
# Environment=MQTT_USERNAME=myuser
# Environment=MQTT_PASSWORD=mypassword
# Environment=MQTT_TLS=true
# Optional: cap the max reconnect backoff while waiting for broker
Environment=MQTT_MAX_RETRY_DELAY=60
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Adjust paths (/home/pi/...) and User/Group to match your setup.

2) Reload systemd, enable and start the service:
```
sudo cp install/sources/cmereboot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart cmereboot.service
sudo systemctl status cmereboot.service
```

3) Check status and logs:
```
sudo systemctl status reboot-system-listener.service
journalctl -u reboot-system-listener.service -e -f
```

Alternative: cron @reboot (simpler, fewer features)
1) Create a small wrapper script:
```
mkdir -p /home/pi/bin
nano /home/pi/bin/start-rebooter.sh
```

Contents:
```
#!/bin/bash
export APP_CONFIG_FILE=/home/pi/cmeresearch_amr_webcontrol/app_config.json
# Optional auth/TLS
# export MQTT_USERNAME=myuser
# export MQTT_PASSWORD=mypassword
# export MQTT_TLS=true
/usr/bin/python3 /home/pi/cmeresearch_amr_webcontrol/install/bin/reboot_system.py --mqtt-listen >> /home/pi/rebooter.log 2>&1
```

Make it executable:
```
chmod +x /home/pi/bin/start-rebooter.sh
```

2) Add to cron for user pi:
```
crontab -e
```
Add the line:
```
@reboot /home/pi/bin/start-rebooter.sh
```

Notes and permissions
- For the Pi to actually reboot, the effective user must have permission to invoke reboot. The script tries systemctl reboot, reboot, or shutdown -r now via sudo.
- Configure sudoers (visudo) to allow the chosen user to run reboot/shutdown without a password. Example:
```
pi ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/reboot
```
- Ensure paho-mqtt is installed in the Python environment used by the service.
- The listener prints informative messages and will keep retrying the broker connection until it comes up; stop it with Ctrl+C (foreground) or systemctl stop.

## Project layout
Key paths relative to repo root:
- manage.py: Django entrypoint
- django_project/: Settings, URLs, WSGI/ASGI, MQTT client integration
- amr_control/: Core views, URLs, templates entrypoint
- templates/amr_control/viewport.html: Frontend dashboard
- app_config.json: Runtime configuration (see example)
- Dockerfile: Containerized development runtime


## Troubleshooting
- MQTT not connecting: Verify broker_url/port and network reachability. Check broker logs. The app logs a message when connecting and subscribes to the configured SUBSCRIBE_TOPIC.
- CSRF issues: The dashboard uses the CSRF cookie to POST control actions. Ensure cookies are enabled and the site is served from a consistent host.
- 400/403 on POST actions: Confirm you are using the dashboard UI; it injects X-Requested-With and CSRF headers.
- Shutdown/Restart has no effect: Ensure sudoers is configured and that the process has permissions. In Docker, this typically won’t affect the host without extra privileges.


## License
GPL-3.0-only, see [LICENSE](LICENSE). The bundled nipplejs
(`amr_control/static/amr_control/vendor/`) is MIT, see its license file there.


## MQTT Reboot Listener (standalone)

A standalone script listens for a reboot trigger over MQTT and reboots the host.

Path: scripts/mqtt_rebooter.py

Usage:
- Install deps: pip install -r requirements.txt
- Run: python3 scripts/mqtt_rebooter.py

Configuration (environment variables):
- MQTT_BROKER_URL: MQTT broker host (default: localhost)
- MQTT_BROKER_PORT: MQTT broker port (default: 1883)
- MQTT_REBOOT_TOPIC: Topic to subscribe for reboot triggers (default: amr_control/reboot)
- APP_CONFIG_FILE: Optional path to app_config.json. The script also attempts repo_root/app_config.json.
  It reads:
  - mqtt.broker_url, mqtt.broker_port, mqtt.reboot_topic
  - topics.reboot (alternative place for the reboot topic)

Accepted payloads:
- Plain text containing "reboot" or "restart" (case-insensitive)
- JSON: {"action":"reboot"} or {"command":"reboot"}

Reboot behavior:
- If running in Docker with /var/run/docker.sock and reboot.sh present, it invokes reboot.sh to reboot the host.
- Otherwise it tries install/bin/restartSystem (sudo reboot now), then falls back to systemctl reboot or reboot.

Note: Reboot requires appropriate privileges. In containers, host reboot requires special privileges and is generally discouraged.
