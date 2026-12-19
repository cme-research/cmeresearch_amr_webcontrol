from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required, login_required
from django_project import robot_config as rc
from django_project import mqtt_client as _mc

# Create your views here.
from django.http import HttpResponse, JsonResponse, FileResponse, Http404
import time
from django.http import StreamingHttpResponse
from django.views.decorators.http import require_POST, require_GET
import subprocess
import shutil
import threading
import uuid
import math
import os
import re


def is_ajax(request):
    """Check if the request is an AJAX request."""
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'

from django_project.mqtt_client import (
    register_subscriber, unregister_subscriber, get_connection_status,
    send_movement_command,
    send_move_base_goal, get_current_pose, get_map_data, mqtt_client,
    VELOCITY_DEFAULTS, send_robot_command, get_current_robot_state,
    get_nav_status, get_nav_feedback, get_system_stats, get_motor_feedback,
    get_map_id, LIMITS, DOCKER_LOG_CONTAINER, get_data_ages, robot_alive,
)
from .models import RobotPose
import json
import paho.mqtt.client as mqtt


# Server-side velocity caps. Browser-side clamps exist too, but never trust
# the browser — these are the authoritative limits enforced before MQTT publish.
# Config-driven (app_config "limits"); defaults match cmexaiii's stepper ceiling.
MAX_LINEAR_X = LIMITS.get('max_linear_x', 0.31)   # m/s, forward/backward
MAX_LINEAR_Y = LIMITS.get('max_linear_y', 0.3)    # m/s, lateral strafe (mecanum)
MAX_ANGULAR_Z = LIMITS.get('max_angular_z', 0.8)  # rad/s, yaw


def _clamp(value, limit):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    if v != v:  # NaN
        return 0.0
    if v > limit:
        return limit
    if v < -limit:
        return -limit
    return v

def teleop_view(request):
    """Phone-first teleop page: status mini-row + joystick.

    The joystick scales full deflection to the *configured* limits (it used to
    hard-code 0.4 m/s against a 0.31 m/s server cap, so the outer part of the
    stick did nothing) and locks the strafe axis on a diff-drive robot.
    """
    return render(request, 'amr_control/teleop.html', {
        'active_page': 'teleop',
        'joy_limits': {
            'max_linear_x': _mc.LIMITS.get('max_linear_x', MAX_LINEAR_X),
            'max_linear_y': (0.0 if _mc.DRIVE_TYPE == 'diff'
                             else _mc.LIMITS.get('max_linear_y', MAX_LINEAR_Y)),
            'max_angular_z': _mc.LIMITS.get('max_angular_z', MAX_ANGULAR_Z),
        },
        'drive_type': _mc.DRIVE_TYPE,
    })


def mission_view(request):
    """Mission control: start mission, e-stop, reset."""
    return render(request, 'amr_control/mission.html', {'active_page': 'mission'})


def navigation_view(request):
    """Navigation: map, position, nav status, velocity, saved poses."""
    saved_poses = RobotPose.objects.all().order_by('-created_at')
    return render(request, 'amr_control/navigation.html', {
        'active_page': 'navigation',
        'saved_poses': saved_poses,
        'suggested_pose_name': next_pose_name(),
        'map_id': get_map_id(),
        # The save just requested, so the page can show its result once.
        'map_save_id': request.session.pop('map_save_id', ''),
    })


def logs_view(request):
    """Docker container logs (SSE)."""
    return render(request, 'amr_control/logs.html', {'active_page': 'logs'})


# Backwards-compatible alias: old code paths / templates that still reference
# button_page resolve here. Renders the new teleop page.
def button_view(request):
    return teleop_view(request)


def handle_button(request):
    """Handle button clicks and call corresponding methods."""
    if request.method == 'POST':
        button_type = request.POST.get('button_type')  # Get the button clicked

        # Original buttons
        if button_type == 'button1':
            return button1_action(request)
        elif button_type == 'button2':
            return button2_action(request)
        elif button_type == 'button3':
            return button3_action(request)

        # Pose management buttons
        elif button_type == 'save_pose':
            # Empty -> save_current_pose auto-generates a "Pose N" name.
            pose_name = request.POST.get('pose_name', '')
            return save_current_pose(request, pose_name)
        elif button_type == 'navigate_to_pose':
            pose_id = request.POST.get('pose_id')
            if pose_id:
                return navigate_to_pose(request, pose_id)
            else:
                messages.error(request, "No pose selected")
                return redirect('navigation')

    return HttpResponse("Invalid request.", status=400)


def button1_action(request):
    """Send start_mission command to the robot state machine via MQTT."""
    success = send_robot_command("start_mission")
    message = "Mission started" if success else "Failed to send start_mission command"
    status = "success" if success else "error"
    if is_ajax(request):
        return JsonResponse({'status': status, 'message': message})
    if success:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect('button_page')


def button2_action(request):
    """Send emergency_stop command to the robot state machine via MQTT."""
    success = send_robot_command("emergency_stop")
    _audit(request.user, 'e_stop', 'sent' if success else 'not sent (MQTT not connected)')
    message = "Emergency stop sent" if success else "Failed to send emergency_stop command"
    status = "success" if success else "error"
    if is_ajax(request):
        return JsonResponse({'status': status, 'message': message})
    if success:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect('button_page')


RESET_SENT_MESSAGE = ('Reset sent - the robot clears the e-stop only while it is standing '
                      'still, watch the state badge')


def button3_action(request):
    """Send reset command to clear emergency stop and return to idle via MQTT.

    Only for a logged-in operator (the login middleware already enforces it;
    checked here again because clearing an e-stop must never be anonymous).
    sm_robot refuses the reset while the robot is moving; the request does
    not wait for that, the page watches the robot_state the robot reports.
    """
    if not getattr(request.user, 'is_authenticated', False):
        _audit(request.user, 'e_stop_reset', 'refused: not logged in')
        return JsonResponse(
            {'status': 'error', 'message': 'Login required', 'login_required': True},
            status=401)
    success = send_robot_command("reset")
    _audit(request.user, 'e_stop_reset', 'sent' if success else 'not sent (MQTT not connected)')
    message = RESET_SENT_MESSAGE if success else "Failed to send reset command"
    status = "success" if success else "error"
    if is_ajax(request):
        return JsonResponse({'status': status, 'message': message})
    if success:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect('button_page')


@require_POST
def joystick_cmd(request):
    """Continuous teleop endpoint for the touch-joystick UI.

    Accepts JSON {linear_x, linear_y, angular_z}. Each axis is clamped to the
    server-side maximum before the TwistStamped is published. Returns the
    actually-published values so the browser can show clamp feedback.
    """
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON'}, status=400)

    # Read caps live from mqtt_client so a config save (reload_runtime_config)
    # takes effect without restarting the webapp.
    lx = _clamp(payload.get('linear_x', 0.0), _mc.LIMITS.get('max_linear_x', MAX_LINEAR_X))
    ly = _clamp(payload.get('linear_y', 0.0), _mc.LIMITS.get('max_linear_y', MAX_LINEAR_Y))
    az = _clamp(payload.get('angular_z', 0.0), _mc.LIMITS.get('max_angular_z', MAX_ANGULAR_Z))
    if _mc.DRIVE_TYPE == 'diff':
        ly = 0.0  # a diff-drive base cannot strafe

    # Out-of-order protection: the browser aborts a superseded request, but an
    # aborted request may still reach the server *after* the zero sent on
    # stick release -- the robot would then drive on for up to 0.5 s.
    # Commands carry (sid, seq); a non-zero command older than the newest one
    # seen for that page is dropped. Zero is always published.
    moving = (lx, ly, az) != (0.0, 0.0, 0.0)
    stale = _is_stale_joystick_command(payload.get('sid'), payload.get('seq'))  # records zeros too
    if moving and stale:
        return JsonResponse({'status': 'stale', 'sent': None,
                             'mqtt_connected': get_connection_status()}, status=200)

    ok = send_movement_command(linear_x=lx, linear_y=ly, angular_z=az)
    return JsonResponse({
        'status': 'success' if ok else 'error',
        'sent': {'linear_x': lx, 'linear_y': ly, 'angular_z': az},
        'mqtt_connected': get_connection_status(),
        'robot_alive': robot_alive(),
    }, status=200 if ok else 503)


@login_not_required
@require_POST
def estop_view(request):
    """Emergency stop, reachable from every page -- also without a login.

    Stopping must never be blocked by an expired session; CSRF protection
    still applies, so a foreign web page cannot trigger it. Publishes a zero
    twist (immediate brake via twist_mux) and the latching ``emergency_stop``
    state-machine command (QoS 1, so Nav2 cannot simply resume driving). The
    response only says the command left the webapp; the page confirms the
    e-stop from the robot_state the robot reports back.
    """
    zero_ok = send_movement_command(linear_x=0.0, linear_y=0.0, angular_z=0.0)
    estop_ok = send_robot_command("emergency_stop")
    ok = zero_ok and estop_ok
    _audit(request.user, 'e_stop', 'sent' if ok else 'not sent (MQTT not connected)')
    return JsonResponse({
        'status': 'success' if ok else 'error',
        'message': ('Emergency stop sent - waiting for the robot to confirm'
                    if ok else 'Emergency stop could NOT be sent (MQTT not connected)'),
        'mqtt_connected': get_connection_status(),
        'robot_alive': robot_alive(),
    }, status=200 if ok else 503)


_joy_last_seq = {}          # page session id -> newest seq seen
_JOY_MAX_SESSIONS = 64


def _is_stale_joystick_command(sid, seq):
    """True if (sid, seq) is older than a command already seen for sid.

    Commands without sid/seq (older clients) are never treated as stale.
    """
    if not isinstance(sid, str) or not sid or isinstance(seq, bool) or not isinstance(seq, int):
        return False
    last = _joy_last_seq.get(sid)
    if last is not None and seq <= last:
        return True
    if last is None and len(_joy_last_seq) >= _JOY_MAX_SESSIONS:
        _joy_last_seq.pop(next(iter(_joy_last_seq)))  # forget the oldest page
    _joy_last_seq[sid] = seq
    return False


def next_pose_name():
    """Suggest the first free "Pose N" name (skips names already in use)."""
    existing = set(RobotPose.objects.values_list('name', flat=True))
    n = 1
    while f"Pose {n}" in existing:
        n += 1
    return f"Pose {n}"


def save_current_pose(request, pose_name):
    """
    Save the current robot pose to the database.

    Args:
        request: The HTTP request object
        pose_name (str): Name for the saved pose. If blank, an auto-generated
            "Pose N" name is used.

    Returns:
        HttpResponse: Redirect to the main page with a success message
    """
    # Fall back to a suggested name when the user leaves the field empty.
    pose_name = (pose_name or "").strip() or next_pose_name()

    # Capture the current *actual* pose (from odometry) and the map it belongs
    # to, plus an automatic created_at timestamp (model default).
    current_pose = get_current_pose()
    map_id = get_map_id()
    if map_id is None:
        messages.error(request, "Pose not saved: navigation is not running, "
                                "so the robot's position on the map is unknown.")
        return redirect('navigation')

    try:
        # Create a new RobotPose object
        pose = RobotPose(
            name=pose_name,
            position_x=current_pose['position']['x'],
            position_y=current_pose['position']['y'],
            orientation_z=current_pose['orientation']['z'],
            map_id=map_id,
        )
        pose.save()
        # Add success message
        messages.success(request, f"Pose '{pose_name}' saved successfully!")
        # Stay on the navigation page (where the pose form lives).
        return redirect('navigation')
    except Exception as e:
        print(f"Error saving pose: {e}")
        messages.error(request, f"Error saving pose: {e}")
        return redirect('navigation')


def navigate_to_pose(request, pose_id):
    """
    Send a navigation goal to move the robot to a saved pose.

    Args:
        request: The HTTP request object
        pose_id (int): ID of the saved pose

    Returns:
        HttpResponse: Redirect to the main page with a success or error message
    """
    try:
        # Get the pose from the database
        pose = RobotPose.objects.get(id=pose_id)

        # A pose is only meaningful on the map it was recorded on.
        current_map = get_map_id()
        if current_map is None:
            messages.error(request, "Not sent: navigation is not running.")
            return redirect('navigation')
        if not _mc.pose_fits_current_map(pose.map_id):
            messages.error(
                request,
                f"Pose '{pose.name}' was saved on map '{pose.map_id or 'unknown'}', "
                f"but the robot is on map '{current_map}' - not sent.")
            return redirect('navigation')

        # Send the move_base_goal command
        success = send_move_base_goal(
            position_x=pose.position_x,
            position_y=pose.position_y,
            orientation_z=pose.orientation_z
        )

        if success:
            messages.success(request, f"Navigating to pose '{pose.name}'")
        else:
            messages.error(request, "Failed to send navigation goal")
        return redirect('navigation')
    except RobotPose.DoesNotExist:
        messages.error(request, "Pose not found")
        return redirect('navigation')
    except Exception as e:
        print(f"Error navigating to pose: {e}")
        messages.error(request, f"Error navigating to pose: {e}")
        return redirect('navigation')


def get_map_view(request):
    """Return the current 2D SLAM map data as JSON."""
    map_data = get_map_data()
    return JsonResponse(map_data)


@require_POST
def shutdown_pi(request):
    """Request shutdown via MQTT instead of directly calling system shutdown.

    Publishes a message to the MQTT topic 'amr_control/system/shutdown'.
    An external supervisor should handle the actual shutdown.
    """
    topic = 'amr_control/system/shutdown'
    payload = 'true'

    try:
        if not get_connection_status():
            message = 'Cannot send shutdown: MQTT client not connected'
            status = 'error'
            code = 200
        else:
            result = mqtt_client.publish(topic, payload)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                message = 'Shutdown request sent via MQTT.'
                status = 'success'
                code = 200
            else:
                message = f'Failed to publish shutdown MQTT message (rc={result.rc}).'
                status = 'error'
                code = 200
    except Exception as e:
        message = f'Error sending shutdown MQTT message: {e}'
        status = 'error'
        code = 200

    if is_ajax(request):
        return JsonResponse({'status': status, 'message': message}, status=code)

    if status == 'success':
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect('button_page')


@require_POST
def restart_pi(request):
    """Request restart via MQTT instead of directly calling system shutdown.

    Publishes a message to the MQTT topic 'amr_control/system/shutdown' with payload 'restart'.
    An external supervisor should handle the actual reboot.
    """
    topic = 'amr_control/system/reboot'
    payload = 'true'

    try:
        if not get_connection_status():
            message = 'Cannot send restart: MQTT client not connected'
            status = 'error'
            code = 200
        else:
            result = mqtt_client.publish(topic, payload)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                message = 'Restart request sent via MQTT.'
                status = 'success'
                code = 200
            else:
                message = f'Failed to publish restart MQTT message (rc={result.rc}).'
                status = 'error'
                code = 200
    except Exception as e:
        message = f'Error sending restart MQTT message: {e}'
        status = 'error'
        code = 200

    if is_ajax(request):
        return JsonResponse({'status': status, 'message': message}, status=code)

    if status == 'success':
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect('button_page')


@require_GET
def map_image(request):
    """Serve the map image from /robot/data/map.png.

    Returns 404 if the file is missing. Intended for display in the dashboard.
    """
    import os
    img_path = '/robot/data/map.png'
    if not os.path.exists(img_path):
        return HttpResponse(status=404)
    try:
        return FileResponse(open(img_path, 'rb'), content_type='image/png')
    except Exception:
        # If file cannot be opened/read for some reason
        return HttpResponse(status=404)


def docker_logs_stream(request):
    """Stream the configured container's logs to the frontend using SSE.

    Only the configured container (``docker_log_container``) can be tailed:
    the name used to come straight from the query string. The ``docker logs
    -f`` child is terminated when the browser disconnects -- before, every
    (re)connect leaked one process.
    """
    container = _mc.DOCKER_LOG_CONTAINER
    try:
        tail = str(min(max(int(request.GET.get('tail', '100')), 0), 1000))
    except ValueError:
        tail = '100'

    def event_stream():
        proc = None
        try:
            proc = subprocess.Popen(
                ['docker', 'logs', '-f', '--tail', tail, '--', container],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            for line in proc.stdout:
                escaped = json.dumps(line.rstrip('\n'))
                yield f"data: {escaped}\n\n"
        except Exception as e:
            yield f"data: {json.dumps(f'Error: {e}')}\n\n"
        finally:
            # Runs when the client disconnects (generator closed).
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()

    return StreamingHttpResponse(event_stream(), content_type='text/event-stream')


def versions_view(request):
    """Return the deployed version of every service container as JSON.

    Read via the Docker socket (see amr_control.versions); reflects exactly
    what is running on the robot. `?refresh=1` bypasses the short cache.
    """
    from .versions import get_service_versions
    force = request.GET.get('refresh') in ('1', 'true', 'yes')
    return JsonResponse({'services': get_service_versions(force=force)})


def mqtt_stream_view(request):
    """Stream MQTT messages to the frontend using SSE."""

    def event_stream():
        # Each SSE connection gets its own bounded queue. MQTT callbacks
        # broadcast to every registered subscriber, so multiple browser tabs
        # each receive the full stream instead of stealing messages from one
        # another via a single shared queue. The queue is unregistered in the
        # finally block when the client disconnects (the generator is closed),
        # so subscribers don't accumulate.
        subscriber = register_subscriber()
        last_status = None
        last_status_time = 0

        try:
            while True:
                current_time = time.time()
                current_status = get_connection_status()

                # Drain the whole backlog each tick and keep only the newest
                # sample. on_message enqueues odometry at the controller's
                # 50 Hz publish_rate; the display only needs the latest value,
                # so coalescing to it keeps the panels live (rather than
                # replaying a growing backlog) and keeps the queue near-empty.
                # State carried separately in module globals (robot_state /
                # nav_status / system_stats / motor_feedback) is re-attached
                # below and also re-sent by the heartbeat, so dropping the
                # older queued items loses nothing.
                latest_any = None
                latest_odom = None
                while not subscriber.empty():
                    item = subscriber.get()
                    latest_any = item
                    if 'linear' in item:      # odometry sample (twist + pose)
                        latest_odom = item
                message = latest_odom if latest_odom is not None else latest_any

                # Send a message if there's one in the queue
                if message is not None:
                    # Copy before mutating: the same dict object is broadcast
                    # to every subscriber, so adding keys must not touch the
                    # shared instance.
                    message = dict(message)
                    rs = get_current_robot_state()
                    message['mqtt_connected'] = current_status
                    message['robot_alive'] = robot_alive()
                    message['data_ages'] = get_data_ages()
                    message.setdefault('robot_state', rs['state'])
                    message.setdefault('driver_names', rs.get('driver_names', []))
                    message.setdefault('driver_states', rs.get('driver_states', []))
                    message.setdefault('nav_status', get_nav_status())
                    message.setdefault('nav_feedback', get_nav_feedback())
                    message.setdefault('system_stats', get_system_stats())
                    message.setdefault('motor_feedback', get_motor_feedback())
                    # Re-attach the latest robot pose. on_pose_message broadcasts
                    # position/orientation on their own frame, but the coalescing
                    # above prefers the odometry frame whenever one is queued —
                    # and odometry streams continuously — so a standalone pose
                    # frame is almost always dropped. Carrying it as state here
                    # (like nav_status/robot_state) keeps the Position tile live.
                    _cp = get_current_pose()
                    message.setdefault('position', _cp['position'])
                    message.setdefault('orientation', _cp['orientation'])
                    yield f"data: {json.dumps(message)}\n\n"
                    last_status = current_status
                    last_status_time = current_time
                # Send a status update every 5 seconds if status changed or no message was sent in the last 5 seconds
                elif current_status != last_status or (current_time - last_status_time) > 5:
                    rs = get_current_robot_state()
                    status_message = {
                        'mqtt_connected': current_status,
                        'robot_alive': robot_alive(),
                        'data_ages': get_data_ages(),
                        'status_update': True,
                        'robot_state': rs['state'],
                        'driver_names': rs.get('driver_names', []),
                        'driver_states': rs.get('driver_states', []),
                        'nav_status': get_nav_status(),
                        'nav_feedback': get_nav_feedback(),
                        'system_stats': get_system_stats(),
                        'motor_feedback': get_motor_feedback(),
                        'position': get_current_pose()['position'],
                        'orientation': get_current_pose()['orientation'],
                    }
                    yield f"data: {json.dumps(status_message)}\n\n"
                    last_status = current_status
                    last_status_time = current_time

                time.sleep(0.1)  # ~10 Hz: responsive display, queue stays empty
        finally:
            unregister_subscriber(subscriber)

    return StreamingHttpResponse(event_stream(), content_type='text/event-stream')


# ── Configuration page (Phase 2) ────────────────────────────────────────────
# Editable fields on the config page, as (dotted robot.yaml key, kind). Form
# field names replace '.' with '__'. nav_launch is handled via a mode select.
_STR, _INT, _FLOAT = 'str', 'int', 'float'
CONFIG_FIELDS = [
    ('identity.robot', _STR),
    ('identity.instance', _STR),
    ('identity.name', _STR),
    ('ros.domain_id', _INT),
    ('control.drive_type', _STR),
    ('control.limits.max_linear_x', _FLOAT),
    ('control.limits.max_linear_y', _FLOAT),
    ('control.limits.max_angular_z', _FLOAT),
    ('control.velocities.forward', _FLOAT),
    ('control.velocities.backward', _FLOAT),
    ('control.velocities.left', _FLOAT),
    ('control.velocities.right', _FLOAT),
    ('control.velocities.rotate_cw', _FLOAT),
    ('control.velocities.rotate_ccw', _FLOAT),
    ('map.map_id', _STR),
    ('map.width', _INT),
    ('map.height', _INT),
    ('map.resolution', _FLOAT),
    ('map.origin_x', _FLOAT),
    ('map.origin_y', _FLOAT),
]


def _coerce(kind, raw):
    """Form text -> int/float/str. Raises ValueError for anything else."""
    raw = (raw or '').strip()
    if kind in (_INT, _FLOAT):
        number = float(raw)
        if not math.isfinite(number):     # 'inf' would lift a velocity limit
            raise ValueError(raw)
        if kind == _INT:
            if not number.is_integer():
                raise ValueError(raw)
            return int(number)
        return number
    return raw


@login_required
def config_view(request):
    """Render / save robot.yaml. Behind the shared-operator login."""
    cfg = rc.load_config()

    if request.method == 'POST':
        changed_boot = False
        errors = []
        for key, kind in CONFIG_FIELDS:
            field = key.replace('.', '__')
            if field not in request.POST:
                continue
            try:
                val = _coerce(kind, request.POST.get(field))
            except (ValueError, TypeError):
                errors.append(key)
                continue
            if rc.get(cfg, key) != val:
                rc.set_(cfg, key, val)
                if key in rc.BOOT_TIME_FIELDS:
                    changed_boot = True

        # Nav mode select -> ros.nav_launch filename (derived from robot type).
        mode = (request.POST.get('nav_mode') or '').strip()
        if mode in ('mapping', 'localization'):
            robot = rc.get(cfg, 'identity.robot', 'cmexaiii')
            new_launch = f"{robot}_nav_{mode}.launch.py"
            if rc.get(cfg, 'ros.nav_launch') != new_launch:
                rc.set_(cfg, 'ros.nav_launch', new_launch)
                changed_boot = True

        # Allow-list check of the whole result before anything is written:
        # these values end up in the robot's start-up files (.compose.env,
        # bridge.conf) via render_config.
        problems = rc.validate(cfg)
        if errors or problems:
            if errors:
                messages.error(request, "Invalid values for: " + ", ".join(errors))
            for problem in problems:
                messages.error(request, problem)
            messages.error(request, "Nothing was saved.")
        else:
            try:
                rc.save_config(cfg)
                if changed_boot:
                    messages.warning(
                        request,
                        "Saved. Boot-time changes (robot type, instance, domain, nav mode) "
                        "need a container restart to take effect — use “Apply & restart” "
                        "below (or redeploy the robot).")
                else:
                    # Runtime-only change: refresh the live config so it takes
                    # effect immediately, no restart.
                    _mc.reload_runtime_config()
                    messages.success(request, "Saved and applied live (runtime settings).")
            except Exception as e:
                messages.error(request, f"Could not write robot.yaml: {e}")
        return redirect('config')

    # GET
    nav_launch = rc.get(cfg, 'ros.nav_launch', '') or ''
    nav_mode = 'localization' if 'localization' in nav_launch else 'mapping'
    return render(request, 'amr_control/config.html', {
        'active_page': 'config',
        'cfg': cfg,
        'config_path': rc.ROBOT_CONFIG_PATH,
        'nav_mode': nav_mode,
    })


# ── One-click Apply (Phase 3) ───────────────────────────────────────────────
# Renders robot.yaml -> .compose.env + bridge.conf and recreates the ROS
# containers so BOOT-TIME changes take effect. Talks to the Docker daemon via a
# socket-proxy (DOCKER_HOST), and needs the cmexa_install deploy dir bind-mounted
# at its own host path (DEPLOY_DIR) so compose bind-mount paths resolve. When
# DEPLOY_DIR is unset (e.g. local dev, or apply not enabled) the endpoint no-ops
# with a clear message instead of touching anything.
DEPLOY_DIR = os.getenv('DEPLOY_DIR', '')
COMPOSE_FILE_NAME = os.getenv('COMPOSE_FILE', 'docker-compose.prod.yml')
AUDIT_LOG = os.getenv('CONFIG_AUDIT_LOG', '/robot/config/config-audit.log')


def _apply_available():
    return bool(DEPLOY_DIR) and os.path.isdir(DEPLOY_DIR)


def _docker_env():
    env = dict(os.environ)
    if os.getenv('DOCKER_HOST'):
        env['DOCKER_HOST'] = os.getenv('DOCKER_HOST')
    return env


def _audit(user, action, result):
    """Append ``time, user, action, result`` to the audit log (never raises).

    Used for config apply/maps and for the e-stop and its reset.
    """
    try:
        from django.utils import timezone
        who = user.get_username() if getattr(user, 'is_authenticated', False) else 'anonymous'
        with open(AUDIT_LOG, 'a') as f:
            f.write(f"{timezone.now().isoformat()}\t{who}\t{action}\t{result}\n")
    except Exception:
        pass


def _nav_running(robot):
    try:
        r = subprocess.run(['docker', 'ps', '--format', '{{.Names}}'],
                           env=_docker_env(), capture_output=True, text=True, timeout=20)
        return f"{robot}-nav" in r.stdout.split()
    except Exception:
        return False


def _compose(*args, timeout=420):
    cmd = ['docker', 'compose', '--env-file', '.compose.env',
           '-f', COMPOSE_FILE_NAME, '--project-directory', DEPLOY_DIR, *args]
    return subprocess.run(cmd, cwd=DEPLOY_DIR, env=_docker_env(),
                          capture_output=True, text=True, timeout=timeout)


@login_required
@require_POST
def config_apply(request):
    """Render robot.yaml + recreate the ROS containers with the new config."""
    if not _apply_available():
        _audit(request.user, 'apply', 'unavailable')
        messages.error(
            request,
            "One-click apply is not enabled here (deploy dir not mounted). "
            "Redeploy the robot manually to apply boot-time changes.")
        return redirect('config')

    robot = rc.get(rc.load_config(), 'identity.robot', 'cmexaiii')
    try:
        # 1. robot.yaml -> generated .compose.env + rendered bridge.conf
        render_warnings = _render_compose_env()

        # 2. recreate the affected containers with the new env. --no-deps keeps
        #    it off the webapp (this request) and brickd. mosquitto picks up the
        #    re-rendered bridge.conf; nav only if it was running.
        r = _compose('up', '-d', '--no-deps', '--force-recreate', 'mosquitto', 'hardware')
        if r.returncode != 0:
            raise RuntimeError(f"compose up hardware: {(r.stderr or '').strip()[-400:]}")
        if _nav_running(robot):
            r = _compose('--profile', 'nav', 'up', '-d', '--no-deps', '--force-recreate', 'nav')
            if r.returncode != 0:
                raise RuntimeError(f"compose up nav: {(r.stderr or '').strip()[-400:]}")

        _mc.reload_runtime_config()
        _audit(request.user, 'apply', 'ok')
        # e.g. no fleet broker configured -> fleet bridge disabled
        for warning in render_warnings:
            messages.warning(request, warning)
        messages.success(
            request,
            "Applied — config rendered and the robot's containers restarted with "
            "the new settings. (If you changed the instance id, reload this page.)")
    except Exception as e:
        _audit(request.user, 'apply', f'error: {e}')
        messages.error(request, f"Apply failed: {e}")
    return redirect('config')


# ── Maps: save the one being recorded, load a saved one ─────────────────────
# Saving is done by the robot's map_manager node (over MQTT). Loading changes
# robot.yaml and restarts only the nav container, the same way Apply does.
_MAP_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')   # as in map_manager
_map_switch_lock = threading.Lock()


@login_required
@require_GET
def maps_status(request):
    """Current map and saved maps, polled by the navigation page."""
    status = _mc.get_map_status()
    return JsonResponse({'available': status is not None, **(status or {})})


@login_required
@require_POST
def map_save(request):
    """Save the map being recorded; with then=navigate, go on to use it.

    "Save & navigate" switches to localization on the new map, starting from
    where the robot is now (map_manager hands the position over).
    """
    name = (request.POST.get('map_name') or '').strip()
    navigate = request.POST.get('then') == 'navigate'
    command_id = uuid.uuid4().hex
    status = _mc.get_map_status()
    if status is None:
        messages.error(request, "Map not saved: navigation is not running.")
    elif status.get('mode') != 'mapping':
        messages.error(request, "Only a map that is being recorded can be saved.")
    elif not _MAP_NAME_RE.fullmatch(name):
        messages.error(request, "Use only letters, digits, - and _ in the map name.")
    elif name in [m['name'] for m in status['maps']]:
        messages.error(request, f"A map named '{name}' already exists. Choose another name.")
    elif RobotPose.objects.filter(map_id=name).exists():
        messages.error(request, f"There are saved poses for an earlier map '{name}'. "
                                "Choose another name.")
    elif navigate and not _mc.robot_standing_still():
        messages.error(request, "Map not saved: stop the robot first.")
    elif navigate:
        _save_and_navigate(request, name, command_id)
    elif _mc.send_map_save(name, command_id):
        request.session['map_save_id'] = command_id
        messages.info(request, f"Saving map '{name}'…")
    else:
        messages.error(request, "Map not saved: no MQTT connection.")
    return redirect('navigation')


MAP_SAVE_WAIT_S = 70   # map_manager itself gives up after 60 s


def _save_and_navigate(request, name, command_id):
    if not _mc.send_map_save(name, command_id, navigate=True):
        messages.error(request, "Map not saved: no MQTT connection.")
        return
    result = _wait_for_map_result(command_id)
    if result is None:
        messages.error(request, "Map not saved: the robot did not answer.")
    elif not result.get('ok'):
        messages.error(request, str(result.get('message') or "Map not saved."))
    elif not result.get('start_pose'):
        messages.warning(request, f"Map '{name}' is saved, but the robot's position is "
                                  "unknown. Put it where the map was started and load the map.")
    else:
        messages.success(request, f"Map '{name}' saved.")
        _switch_map(request, 'localization', name)


def _wait_for_map_result(command_id):
    """The robot's result for a map command, or None if none arrives."""
    deadline = time.monotonic() + MAP_SAVE_WAIT_S
    while time.monotonic() < deadline:
        result = (_mc.get_map_status() or {}).get('last_result') or {}
        if result.get('id') == command_id:
            return result
        time.sleep(0.2)
    return None


@login_required
@require_POST
def map_load(request):
    """Switch to localization on a saved map."""
    name = (request.POST.get('map_name') or '').strip()
    status = _mc.get_map_status()
    if status is None:
        messages.error(request, "Map not loaded: navigation is not running.")
    elif name not in [m['name'] for m in status['maps']] or not _MAP_NAME_RE.fullmatch(name):
        messages.error(request, "Map not loaded: the robot has no such map.")
    else:
        _switch_map(request, 'localization', name)
    return redirect('navigation')


@login_required
@require_POST
def map_new(request):
    """Start recording a new map."""
    _switch_map(request, 'mapping', None)
    return redirect('navigation')


def _switch_map(request, mode, name):
    """Write mode/map to robot.yaml and restart the nav container with it."""
    if not _apply_available():
        messages.error(request, "Maps cannot be switched here (deploy dir not mounted).")
        return
    if not _mc.robot_standing_still():
        messages.error(request, "Stop the robot first. Maps can only be switched while "
                                "it stands still and reports its speed.")
        return
    if not _map_switch_lock.acquire(blocking=False):
        messages.error(request, "Another map is already being loaded.")
        return
    action = f'map {mode} {name or ""}'.strip()
    old = new = None
    try:
        # The file itself, not load_config(): that falls back to a cmexaiii
        # skeleton, which must never be written over a robot's real config.
        with open(rc.ROBOT_CONFIG_PATH) as f:
            old = f.read()
        cfg = rc.load_config()
        robot = rc.robot_type(cfg)
        rc.set_(cfg, 'ros.nav_launch', f'{robot}_nav_{mode}.launch.py')
        if name:
            rc.set_(cfg, 'ros.nav_map', name)
        rc.save_config(cfg)
        new = True
        _render_compose_env()
        if name:
            with open(os.path.join(DEPLOY_DIR, '.compose.env')) as f:
                # cmexa_install >= #135 single-quotes every value; older
                # versions wrote it bare. Accept both.
                lines = f.read().splitlines()
                if f"NAV_MAP='{name}'" not in lines and f'NAV_MAP={name}' not in lines:
                    raise RuntimeError("the robot's cmexa_install is too old to load maps")
        _mc.forget_map_status()
        r = _compose('--profile', 'nav', 'up', '-d', '--no-deps', '--force-recreate', 'nav')
        if r.returncode != 0:
            raise RuntimeError(f"compose up nav: {(r.stderr or '').strip()[-400:]}")
    except Exception as e:
        if new:
            # Don't let a later deploy pick up a switch that failed.
            try:
                with open(rc.ROBOT_CONFIG_PATH, 'w') as f:
                    f.write(old)
                _render_compose_env()
            except Exception as e2:
                print(f"map switch: could not restore the config: {e2}")
        _audit(request.user, action, f'error: {e}')
        messages.error(request, f"Map not switched: {e}")
    else:
        _audit(request.user, action, 'ok')
        messages.success(request, (f"Loading map '{name}'" if name else "Starting a new map")
                         + " - navigation is restarting, this takes about 30 seconds.")
    finally:
        _map_switch_lock.release()


def _render_compose_env():
    """robot.yaml -> generated .compose.env + rendered bridge.conf.

    Returns render_config's warnings (stderr paragraphs starting with
    'WARNING:'), e.g. that no fleet broker is configured.
    """
    r = subprocess.run(
        ['python3', 'scripts/render_config.py', '--config', 'robot.yaml',
         '--emit-env', '.compose.env', '--render-bridge'],
        cwd=DEPLOY_DIR, env=_docker_env(), capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"render_config: {(r.stderr or r.stdout).strip()[:300]}")
    return _render_warnings(r.stderr or '')


def _render_warnings(stderr):
    """'WARNING: ...' paragraphs (with indented continuation lines) as strings."""
    found = []
    for line in stderr.splitlines():
        if line.startswith('WARNING:'):
            found.append(line.strip())
        elif found and line.startswith(' ') and line.strip():
            found[-1] += ' ' + line.strip()
    return found
