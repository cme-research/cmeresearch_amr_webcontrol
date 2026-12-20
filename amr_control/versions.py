"""Deployed service-version introspection.

The webapp talks to the robot over MQTT and is otherwise decoupled from the
ROS2 stack. It has no Docker access; cmexa-control (cmexa_install) reports the
state, image and labels of the stack's containers (``status`` action, see
amr_control.control_client). That is used here to show the *deployed* version
of every service container.

Each image is stamped by CI with the git commit it was built from via the
standard OCI label ``org.opencontainers.image.revision``; the deploy pins the
image to a release tag (e.g. ``jazzy-0.3.0``) via ``WEBAPP_VERSION`` /
``ROBOT_VERSION``. Reading the running container's image tag + that label tells
us exactly what is live without touching the hardware/nav repos at all.

``nav`` is an opt-in compose profile, so its container may be absent — that is
reported as ``running: False`` rather than an error.
"""
import threading
import time

from . import control_client


def service_containers(robot=None):
    """(service key, container name) pairs as named by the cmexa_install compose.

    The ROS containers are named after the robot type (``${ROBOT}-hardware``,
    ``${ROBOT}-nav``); they used to be hard-coded to cmexaiii, so a cmexamini
    showed hardware and nav as down. nav may be absent (opt-in profile).
    """
    if robot is None:
        from django_project.robot_config import robot_type
        robot = robot_type()
    return (
        ('webapp', 'cmexa-webapp'),
        ('hardware', f'{robot}-hardware'),
        ('nav', f'{robot}-nav'),
        ('brickd', 'cmexa-brickd'),
    )


# Versions only change on a redeploy, so a short cache keeps page loads from
# asking the control service every time.
_CACHE_TTL_SEC = 60.0

_cache = {'at': 0.0, 'data': None}
_lock = threading.Lock()


def _tag_from_image(image):
    """Extract the tag from an image ref, ignoring any registry host:port.

    'ghcr.io/cme-research/cmexa_hardware:jazzy-0.3.0' -> 'jazzy-0.3.0'
    'ghcr.io/.../img' (no tag) -> None
    """
    if not image:
        return None
    last_segment = image.rsplit('/', 1)[-1]
    if ':' not in last_segment:
        return None
    return last_segment.rsplit(':', 1)[1]


def _friendly_version(tag, short_sha):
    """Human-facing version string shown on the navbar badge.

    Prefer a pinned release tag (jazzy-0.3.0). When the deploy uses a moving
    tag (``*-latest``/``latest``) the tag is meaningless, so fall back to the
    short git sha, which is always precise.
    """
    if tag and tag != 'latest' and not tag.endswith('-latest'):
        return tag
    if short_sha:
        return short_sha
    return tag or 'unknown'


def _empty_record(container):
    return {
        'container': container,
        'running': False,
        'image': None,
        'tag': None,
        'revision': None,
        'revision_short': None,
        'built': None,
        'version': 'unknown',
    }


def _record(container, info):
    """Version record for one container from its control-service status.

    A missing container (e.g. nav profile disabled) yields ``running: False``
    rather than an error, so the UI can show every service row regardless.
    """
    record = _empty_record(container)
    if not info or not info.get('exists'):
        return record
    image = info.get('image') or ''
    revision = info.get('revision')
    short_sha = revision[:7] if revision else None
    record['running'] = bool(info.get('running'))
    record['image'] = image or None
    record['tag'] = _tag_from_image(image)
    record['revision'] = revision
    record['revision_short'] = short_sha
    record['built'] = info.get('image_created') or info.get('created')
    record['version'] = _friendly_version(record['tag'], short_sha)
    return record


def _collect():
    services = service_containers()
    names = [name for _, name in services]
    if not control_client.available():
        error = 'control service not available'
        status = None
    else:
        try:
            status, error = control_client.status(names), None
        except control_client.ControlError as exc:
            status, error = None, str(exc)
    data = []
    for key, name in services:
        if status is None:
            record = dict(_empty_record(name), error=error)
        else:
            record = _record(name, status.get(name))
        data.append(dict(service=key, **record))
    return data


def get_service_versions(force=False):
    """Return version records for all known service containers (cached)."""
    now = time.time()
    with _lock:
        cached = _cache['data']
        if not force and cached is not None and (now - _cache['at']) < _CACHE_TTL_SEC:
            return cached

    data = _collect()

    with _lock:
        _cache['at'] = time.time()
        _cache['data'] = data
    return data


def get_webapp_version():
    """Convenience: the webapp's own friendly version string (or 'unknown')."""
    for record in get_service_versions():
        if record['service'] == 'webapp':
            return record['version']
    return 'unknown'
