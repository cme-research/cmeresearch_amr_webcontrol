import io
import os
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

OLD_DEFAULT = 'test'   # what older images set on every start


def run(command, env):
    out, err = io.StringIO(), io.StringIO()
    clean = {k: v for k, v in os.environ.items()
             if k not in ('CONFIG_WEB_USER', 'CONFIG_WEB_PASSWORD')}
    with mock.patch.dict(os.environ, {**clean, **env}, clear=True):
        call_command(command, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


class EnsureWebLoginTests(TestCase):
    """Container start: never a built-in password, never a reset."""

    def setUp(self):
        self.User = get_user_model()

    def test_creates_superuser_from_env(self):
        out, err = run('ensure_web_login', {'CONFIG_WEB_USER': 'op', 'CONFIG_WEB_PASSWORD': 's3cretS3cret'})
        user = self.User.objects.get(username='op')
        self.assertTrue(user.is_superuser and user.is_staff and user.is_active)
        self.assertTrue(user.check_password('s3cretS3cret'))
        self.assertEqual(err, '')

    def test_default_user_name_is_admin(self):
        run('ensure_web_login', {'CONFIG_WEB_PASSWORD': 's3cretS3cret'})
        self.assertTrue(self.User.objects.filter(username='admin', is_superuser=True).exists())

    def test_without_password_no_user_and_error(self):
        for env in ({}, {'CONFIG_WEB_PASSWORD': ''}):
            with self.subTest(env=env):
                out, err = run('ensure_web_login', env)
                self.assertFalse(self.User.objects.exists())
                self.assertIn('ERROR', err)
                self.assertIn('deploy.sh', err)

    def test_existing_password_never_changed(self):
        self.User.objects.create_superuser('admin', password='keepMe12345')
        run('ensure_web_login', {'CONFIG_WEB_USER': 'admin', 'CONFIG_WEB_PASSWORD': 'otherPw12345'})
        self.assertTrue(self.User.objects.get(username='admin').check_password('keepMe12345'))

    def test_no_second_superuser_if_one_exists(self):
        self.User.objects.create_superuser('robot', password='keepMe12345')
        run('ensure_web_login', {'CONFIG_WEB_USER': 'admin', 'CONFIG_WEB_PASSWORD': 'otherPw12345'})
        self.assertFalse(self.User.objects.filter(username='admin').exists())

    def test_existing_non_superuser_not_touched(self):
        self.User.objects.create_user('admin', password='keepMe12345')
        out, err = run('ensure_web_login', {'CONFIG_WEB_PASSWORD': 'otherPw12345'})
        user = self.User.objects.get(username='admin')
        self.assertTrue(user.check_password('keepMe12345'))
        self.assertFalse(user.is_superuser)
        self.assertIn('ERROR', err)

    def test_warns_on_old_default_in_env(self):
        out, err = run('ensure_web_login', {'CONFIG_WEB_PASSWORD': OLD_DEFAULT})
        self.assertIn('WARNING', err)
        self.assertIn('old well-known default', err)

    def test_warns_on_user_with_old_default_password(self):
        self.User.objects.create_superuser('robot', password=OLD_DEFAULT)
        out, err = run('ensure_web_login', {'CONFIG_WEB_PASSWORD': 's3cretS3cret'})
        self.assertIn('WARNING', err)
        self.assertIn('robot', err)
        self.assertNotIn(OLD_DEFAULT + ' ', err)

    def test_entrypoint_has_no_built_in_password(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, 'entrypoint.sh')) as f:
            script = f.read()
        self.assertIn('manage.py ensure_web_login', script)
        self.assertNotIn('set_password', script)
        self.assertNotIn("CONFIG_WEB_PASSWORD', '", script)


class SetWebPasswordTests(TestCase):
    """deploy.sh: set (or create) the login from the secret it generated."""

    def setUp(self):
        self.User = get_user_model()

    def test_sets_password_of_existing_user(self):
        self.User.objects.create_superuser('admin', password='oldPw123456')
        out, _ = run('set_web_password', {'CONFIG_WEB_USER': 'admin', 'CONFIG_WEB_PASSWORD': 'newPw1234567'})
        self.assertTrue(self.User.objects.get(username='admin').check_password('newPw1234567'))
        self.assertIn('updated admin', out)
        self.assertNotIn('newPw1234567', out)

    def test_creates_missing_user_as_superuser(self):
        run('set_web_password', {'CONFIG_WEB_PASSWORD': 'newPw1234567'})
        user = self.User.objects.get(username='admin')
        self.assertTrue(user.is_superuser and user.is_staff and user.is_active)
        self.assertTrue(user.check_password('newPw1234567'))

    def test_disables_old_default_password_of_migrated_robot(self):
        self.User.objects.create_superuser('robot', password=OLD_DEFAULT)
        self.User.objects.create_user('other', password='unrelated123')
        out, _ = run('set_web_password', {'CONFIG_WEB_USER': 'admin', 'CONFIG_WEB_PASSWORD': 'newPw1234567'})
        self.assertFalse(self.User.objects.get(username='robot').has_usable_password())
        self.assertTrue(self.User.objects.get(username='other').check_password('unrelated123'))
        self.assertIn('robot', out)

    def test_refuses_empty_short_or_old_default_password(self):
        for env in ({}, {'CONFIG_WEB_PASSWORD': OLD_DEFAULT}, {'CONFIG_WEB_PASSWORD': 'short'}):
            with self.subTest(env=env):
                with self.assertRaises(CommandError):
                    run('set_web_password', env)
        self.assertFalse(self.User.objects.exists())
