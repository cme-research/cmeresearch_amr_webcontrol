"""Set the web login password from CONFIG_WEB_USER/CONFIG_WEB_PASSWORD.

Run by cmexa_install's deploy.sh when it has just created the secret (or on
--reset-web-password):

    docker exec cmexa-webapp python3 manage.py set_web_password

Creates the user as superuser if it is missing. Other users that still have
the old well-known default password get an unusable password, so the old
login stops working on robots deployed with older images.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts import weblogin


class Command(BaseCommand):
    help = "Set the web login password from CONFIG_WEB_USER/CONFIG_WEB_PASSWORD (creates the user if missing)."

    def handle(self, *args, **options):
        name, password = weblogin.env_credentials()
        if not password:
            raise CommandError(f"CONFIG_WEB_PASSWORD is not set. {weblogin.SECRET_HINT}.")
        if len(password) < weblogin.MIN_PASSWORD_LENGTH:
            raise CommandError(f"CONFIG_WEB_PASSWORD must have at least "
                               f"{weblogin.MIN_PASSWORD_LENGTH} characters.")
        if weblogin.is_old_default(password):
            raise CommandError("CONFIG_WEB_PASSWORD is the old well-known default password; "
                               "choose another one.")

        user_model = get_user_model()
        with transaction.atomic():
            user = user_model.objects.filter(username=name).first()
            created = user is None
            if created:
                user = user_model(username=name)
            user.set_password(password)
            user.is_active = user.is_staff = user.is_superuser = True
            user.save()

            disabled = []
            for other in weblogin.users_with_old_default_password():
                other.set_unusable_password()
                other.save(update_fields=['password'])
                disabled.append(other.get_username())

        self.stdout.write(f"web login: {'created' if created else 'updated'} {name}")
        if disabled:
            self.stdout.write("web login: disabled the old default password of: "
                              + ", ".join(disabled))
