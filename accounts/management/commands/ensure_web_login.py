"""Container start: create the web login account if there is none yet.

Creates a superuser ONLY if no superuser exists, and only with the password
from CONFIG_WEB_PASSWORD. Never changes the password of an existing user and
never falls back to a built-in password. Always exits 0 so the webapp (and its
e-stop page, which needs no login) still starts.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from accounts import weblogin


class Command(BaseCommand):
    help = "Create the web login superuser from CONFIG_WEB_USER/CONFIG_WEB_PASSWORD if none exists."

    def handle(self, *args, **options):
        user_model = get_user_model()
        name, password = weblogin.env_credentials()

        if weblogin.is_old_default(password):
            self.stderr.write(
                "WARNING: CONFIG_WEB_PASSWORD is the old well-known default password. "
                f"Set a new one: {weblogin.SECRET_HINT}.")

        if user_model.objects.filter(is_superuser=True).exists():
            self.stdout.write("web login: a superuser exists, password left unchanged")
        elif not password:
            self.stderr.write(
                "ERROR: no web login user exists and CONFIG_WEB_PASSWORD is not set, so none "
                f"was created. The password is not built in: {weblogin.SECRET_HINT}.")
        elif user_model.objects.filter(username=name).exists():
            self.stderr.write(
                f"ERROR: user {name} exists but is no superuser; its password is not "
                "changed at start. Set it with: python3 manage.py set_web_password")
        else:
            user_model.objects.create_superuser(username=name, password=password)
            self.stdout.write(f"web login: created superuser {name}")

        stale = weblogin.users_with_old_default_password()
        if stale:
            self.stderr.write(
                "WARNING: these web login users still have the old well-known default "
                f"password: {', '.join(u.get_username() for u in stale)}. "
                f"Change it: {weblogin.SECRET_HINT}.")
