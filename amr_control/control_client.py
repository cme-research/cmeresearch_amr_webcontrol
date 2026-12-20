"""Client for cmexa-control, the robot's only service with Docker access.

The webapp has no Docker socket, no Docker CLI and no compose. For the few
things it needs it asks cmexa-control (cmexa_install, control/cmexa_control.py)
over a UNIX socket: one JSON request line, JSON lines back. The service knows
only fixed actions with validated parameters:

  apply_config  render robot.yaml, recreate mosquitto + hardware (+ nav)
  restart_nav   render robot.yaml, recreate nav (map load / new map)
  status        state, image and version labels of the stack's containers
  logs          a container's log (allow-listed, tail <= 1000)
"""
import json
import os
import socket

SOCKET_PATH = os.getenv('CMEXA_CONTROL_SOCKET', '/run/cmexa-control/control.sock')

# Apply recreates up to three containers (compose waits for each); the
# service gives each compose call 420 s.
RESTART_TIMEOUT_S = 900
STATUS_TIMEOUT_S = 30
CONNECT_TIMEOUT_S = 5


class ControlError(Exception):
    """The control service refused or failed; str() is its message."""


def available():
    """True if the control service's socket is there (deployed with it)."""
    return os.path.exists(SOCKET_PATH)


def _connect(request, timeout):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(CONNECT_TIMEOUT_S)
        s.connect(SOCKET_PATH)
        s.settimeout(timeout)
        s.sendall((json.dumps(request) + '\n').encode('utf-8'))
        return s
    except OSError as e:
        s.close()
        raise ControlError(f'control service not reachable ({e.__class__.__name__})') from None


def _read_json(f):
    line = f.readline()
    if not line:
        raise ControlError('control service closed the connection')
    try:
        reply = json.loads(line)
    except ValueError:
        raise ControlError('unreadable answer from the control service') from None
    if not isinstance(reply, dict):
        raise ControlError('unreadable answer from the control service')
    return reply


def call(action, timeout=STATUS_TIMEOUT_S, **params):
    """Run one action; its result dict, or ControlError with the service's message."""
    s = _connect({'action': action, **params}, timeout)
    try:
        with s.makefile('r', encoding='utf-8') as f:
            reply = _read_json(f)
    except socket.timeout:
        raise ControlError('the control service did not answer in time') from None
    except OSError as e:
        raise ControlError(f'control service connection failed ({e.__class__.__name__})') from None
    finally:
        s.close()
    if not reply.get('ok'):
        raise ControlError(str(reply.get('error') or 'failed'))
    return reply


def apply_config():
    """Render robot.yaml and recreate the ROS containers.

    Returns {'warnings': [...], 'nav_restarted': bool}.
    """
    return call('apply_config', timeout=RESTART_TIMEOUT_S)


def restart_nav():
    """Render robot.yaml and recreate nav. Returns {'warnings': [...]}."""
    return call('restart_nav', timeout=RESTART_TIMEOUT_S)


def status(containers):
    """{name: record} for the given containers (see cmexa_control.status)."""
    reply = call('status', containers=list(containers))
    return {c['name']: c for c in reply.get('containers', []) if isinstance(c, dict)}


def logs(container, tail, follow=True):
    """Yield the container's log lines; closing the generator ends the stream."""
    s = _connect({'action': 'logs', 'container': container, 'tail': tail,
                  'follow': follow}, None)
    try:
        with s.makefile('r', encoding='utf-8', errors='replace') as f:
            reply = _read_json(f)
            if not reply.get('ok'):
                raise ControlError(str(reply.get('error') or 'failed'))
            for line in f:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if 'line' in item:
                    yield str(item['line'])
                elif item.get('end'):
                    return
    finally:
        s.close()
