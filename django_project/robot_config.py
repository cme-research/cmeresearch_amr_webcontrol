"""Read/write access to robot.yaml (the single source of truth) for the config
page. Phase 2: the webapp can edit robot.yaml; boot-time changes still require a
container restart (Phase 3 will trigger that from the UI)."""
import ipaddress
import os
import re

# Same path the runtime config loader uses (mqtt_client). Compose mounts the
# host robot.yaml here; ROBOT_CONFIG_FILE overrides it (used for local dev).
ROBOT_CONFIG_PATH = os.getenv('ROBOT_CONFIG_FILE', '/robot/config/robot.yaml')

# Which top-level.dotted fields are start-time (need a container restart to take
# effect) vs runtime (re-read on the next webapp reload). Drives the UI split.
BOOT_TIME_FIELDS = ('identity.robot', 'identity.instance', 'ros.domain_id', 'ros.nav_launch')


def _skeleton():
    """Sensible starting config if robot.yaml is missing (mirrors robot.example.yaml)."""
    return {
        'schema_version': 1,
        'identity': {'robot': 'cmexaiii', 'instance': 'cmexaiii-001', 'name': 'CMEXA III'},
        'ros': {'domain_id': 12, 'nav_launch': 'cmexaiii_nav_mapping.launch.py', 'robot_env': 'house'},
        'images': {'robot_version': 'latest', 'webapp_version': 'latest'},
        'host': {'input_gid': ''},
        # No fleet broker by default: its address is per site and set in
        # robot.yaml (mqtt.remote_broker); without it the fleet bridge is off.
        'mqtt': {'broker_url': 'localhost', 'broker_port': 1883, 'remote_broker': ''},
        'control': {
            'drive_type': 'mecanum',
            'limits': {'max_linear_x': 0.31, 'max_linear_y': 0.3, 'max_angular_z': 0.8},
            'velocities': {'forward': 0.2, 'backward': -0.2, 'left': 0.2, 'right': -0.2,
                           'rotate_cw': -0.5, 'rotate_ccw': 0.5},
            'motor_feedback_wheels': ['front_left', 'front_right', 'rear_left', 'rear_right'],
            'docker_log_container': 'cmexaiii-hardware',
        },
        'map': {'map_id': 'cmexaiii_house', 'width': 20, 'height': 20,
                'resolution': 0.05, 'origin_x': -10.0, 'origin_y': -10.0},
    }


def load_config():
    """Return the raw robot.yaml as a dict (skeleton if absent/unreadable)."""
    import yaml
    if os.path.exists(ROBOT_CONFIG_PATH):
        try:
            with open(ROBOT_CONFIG_PATH) as f:
                data = yaml.safe_load(f) or {}
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"robot_config: could not read {ROBOT_CONFIG_PATH}: {e}")
    return _skeleton()


def save_config(data):
    """Persist the config back to robot.yaml.

    Writes in place (truncate + rewrite the same inode) rather than temp+rename:
    robot.yaml is bind-mounted as a single file in the container, and a rename
    would swap the inode out from under the mount.
    """
    import yaml
    text = yaml.safe_dump(data, sort_keys=False, default_flow_style=False)
    with open(ROBOT_CONFIG_PATH, 'w') as f:
        f.write(text)


_ROBOT_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9_-]*$')


def robot_type(data=None):
    """Robot type (identity.robot), e.g. 'cmexaiii' or 'cmexamini'.

    The deploy compose names the ROS containers after it
    (``${ROBOT}-hardware``, ``${ROBOT}-nav``), so this is what the webapp must
    use to find them. Falls back to $ROBOT, then 'cmexaiii'.
    """
    if data is None:
        data = load_config()
    for value in (get(data, 'identity.robot'), os.getenv('ROBOT'), 'cmexaiii'):
        if isinstance(value, str) and _ROBOT_NAME_RE.match(value.strip()):
            return value.strip()
    return 'cmexaiii'


def get(data, dotted, default=None):
    node = data
    for k in dotted.split('.'):
        if not isinstance(node, dict) or k not in node:
            return default
        node = node[k]
    return node


def set_(data, dotted, value):
    keys = dotted.split('.')
    node = data
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    node[keys[-1]] = value


# ── Allow-list for values that reach the robot's start-up files ─────────────
# robot.yaml is compiled by cmexa_install's scripts/render_config.py into
# .compose.env and the mosquitto bridge.conf, so these values end up in files
# that a shell or docker compose reads. render_config.validate() enforces the
# same rules; the webapp checks them itself too so it never writes a value
# render_config would refuse (and stays safe with an older cmexa_install).
# Keep both in step.
ROBOT_TYPES = ('cmexaiii', 'cmexa', 'cmexamini')
DISCOVERY_RANGES = ('LOCALHOST', 'SUBNET')
DRIVE_TYPES = ('mecanum', 'diff')
DOMAIN_ID_MIN, DOMAIN_ID_MAX = 0, 101
NAME_MAX_LEN = 64
INSTANCE_RE = re.compile(r'[a-z0-9][a-z0-9-]{0,62}')
NAV_LAUNCH_RE = re.compile(r'[a-z0-9][a-z0-9_]*\.launch\.py')
MAP_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')   # as in map_manager
_CONTROL_CHARS_RE = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]')
# mqtt.remote_broker (<host>[:port]) and ros.dds_peers (hosts): host name or
# IPv4 address, as in render_config.is_host / parse_broker.
HOSTNAME_RE = re.compile(
    r'(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'
    r'(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*')
PORT_RE = re.compile(r'[1-9][0-9]{0,4}')
DDS_PEERS_MAX = 16


def is_host(value):
    """True for a host name or a dotted IPv4 address (nothing else)."""
    if not isinstance(value, str):
        return False
    if re.fullmatch(r'[0-9.]+', value):
        try:
            ipaddress.IPv4Address(value)
            return True
        except ValueError:
            return False
    return bool(HOSTNAME_RE.fullmatch(value))


def is_broker(value):
    """True for 'host' or 'host:port' (port 1-65535)."""
    if not isinstance(value, str):
        return False
    host, sep, port = value.partition(':')
    if not is_host(host):
        return False
    return not sep or (bool(PORT_RE.fullmatch(port)) and int(port) <= 65535)


def _absent(value):
    return value is None or value == ''


def validate(data):
    """Problems with the config that must stop it being saved ([] = OK).

    Each problem is a sentence an operator can act on. Absent optional fields
    are fine (render_config fills in defaults).
    """
    problems = []

    robot = get(data, 'identity.robot')
    if not _absent(robot) and robot not in ROBOT_TYPES:
        problems.append(f"Robot type must be one of {', '.join(ROBOT_TYPES)}, got {robot!r}.")

    instance = get(data, 'identity.instance')
    if not _absent(instance) and not (
            isinstance(instance, str) and INSTANCE_RE.fullmatch(instance)):
        problems.append(
            "Instance id may only contain lower-case letters, digits and - (starting with "
            f"a letter or digit, at most 63 characters), got {instance!r}.")

    name = get(data, 'identity.name')
    if not _absent(name):
        if not isinstance(name, str):
            problems.append(f"Display name must be text, got {name!r}.")
        elif len(name) > NAME_MAX_LEN:
            problems.append(f"Display name may be at most {NAME_MAX_LEN} characters long.")
        elif _CONTROL_CHARS_RE.search(name):
            problems.append("Display name must not contain control characters (e.g. line breaks).")

    domain = get(data, 'ros.domain_id')
    if domain is not None and (isinstance(domain, bool) or not isinstance(domain, int)
                               or not DOMAIN_ID_MIN <= domain <= DOMAIN_ID_MAX):
        problems.append(
            f"ROS domain id must be a whole number from {DOMAIN_ID_MIN} to {DOMAIN_ID_MAX}, "
            f"got {domain!r}.")

    rng = get(data, 'ros.discovery_range')
    if not _absent(rng) and rng not in DISCOVERY_RANGES:
        problems.append(
            f"ros.discovery_range must be one of {', '.join(DISCOVERY_RANGES)}, got {rng!r}.")

    lan = get(data, 'hardware.brickd_lan')
    if lan is not None and not isinstance(lan, bool):
        problems.append(f"hardware.brickd_lan must be true or false, got {lan!r}.")

    nav_launch = get(data, 'ros.nav_launch')
    if not _absent(nav_launch) and not (
            isinstance(nav_launch, str) and NAV_LAUNCH_RE.fullmatch(nav_launch)):
        problems.append(f"ros.nav_launch must be a launch file name, got {nav_launch!r}.")

    for key, label in (('ros.nav_map', 'ros.nav_map'), ('map.map_id', 'Map id')):
        value = get(data, key)
        if not _absent(value) and not (isinstance(value, str) and MAP_NAME_RE.fullmatch(value)):
            problems.append(
                f"{label} may only contain letters, digits, - and _, got {value!r}.")

    drive = get(data, 'control.drive_type')
    if not _absent(drive) and drive not in DRIVE_TYPES:
        problems.append(f"Drive type must be one of {', '.join(DRIVE_TYPES)}, got {drive!r}.")

    broker = get(data, 'mqtt.remote_broker')
    if not _absent(broker) and not is_broker(broker):
        problems.append(
            "mqtt.remote_broker must be a host name or IPv4 address, optionally with :port "
            f"(e.g. fleet.example.org:1883), got {broker!r}.")

    peers = get(data, 'ros.dds_peers')
    if not _absent(peers):
        if not isinstance(peers, list):
            problems.append(
                f"ros.dds_peers must be a list of host names or IPv4 addresses, got {peers!r}.")
        elif len(peers) > DDS_PEERS_MAX:
            problems.append(f"ros.dds_peers may list at most {DDS_PEERS_MAX} hosts.")
        else:
            bad = [p for p in peers if not is_host(p)]
            if bad:
                problems.append(
                    "ros.dds_peers may only contain host names or IPv4 addresses (no ports), "
                    f"got {bad[0]!r}.")

    return problems
