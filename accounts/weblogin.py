"""The web login account (shared operator login) and its password.

The password is never built in: on a robot, cmexa_install's deploy.sh generates
it once into ``secrets/webapp.env`` and compose passes it to this container as
CONFIG_WEB_USER / CONFIG_WEB_PASSWORD. Used by the management commands
``ensure_web_login`` (container start) and ``set_web_password`` (deploy.sh).
"""
import os

from django.contrib.auth import get_user_model

DEFAULT_USER = 'admin'

# set_web_password refuses shorter ones (deploy.sh generates 20 characters).
MIN_PASSWORD_LENGTH = 12

# Passwords that older webapp images set on every start. Robots deployed with
# those images still have them in their database; never accept them again.
OLD_DEFAULT_PASSWORDS = ('test',)

SECRET_HINT = ("deploy.sh (cmexa_install) generates it in secrets/webapp.env; "
               "run deploy.sh, or deploy.sh --reset-web-password")


def env_credentials():
    """(user, password) from the environment; password may be ''."""
    user = (os.environ.get('CONFIG_WEB_USER') or '').strip() or DEFAULT_USER
    return user, os.environ.get('CONFIG_WEB_PASSWORD') or ''


def is_old_default(password):
    return password in OLD_DEFAULT_PASSWORDS


def users_with_old_default_password():
    """Active users whose password is one of the old built-in defaults."""
    found = []
    for user in get_user_model().objects.filter(is_active=True):
        if user.has_usable_password() and any(
                user.check_password(pw) for pw in OLD_DEFAULT_PASSWORDS):
            found.append(user)
    return found
