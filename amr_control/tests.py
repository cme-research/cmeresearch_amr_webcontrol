from django.test import TestCase, Client
from django.urls import reverse
from unittest import mock


def _isolate_audit_log(test):
    """Point views.AUDIT_LOG at a temp file for this test; return its path."""
    import os
    import shutil
    import tempfile
    from amr_control import views
    d = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, d)
    path = os.path.join(d, 'audit.log')
    patcher = mock.patch.object(views, 'AUDIT_LOG', path)
    patcher.start()
    test.addCleanup(patcher.stop)
    return path


class ViewTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='viewer', password='pw12345')
        self.client.force_login(self.user)
        _isolate_audit_log(self)

    def test_root_page_renders(self):
        resp = self.client.get(reverse('teleop'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'AMR Control')
        self.assertContains(resp, 'joy-arm-btn')

    def test_mission_page_renders(self):
        resp = self.client.get(reverse('mission'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'mission-form')

    def test_navigation_page_renders(self):
        resp = self.client.get(reverse('navigation'))
        self.assertEqual(resp.status_code, 200)
        # Live SLAM map: canvas + rosbridge client, plus pose management form.
        self.assertContains(resp, 'map-canvas')
        self.assertContains(resp, 'rosbridge-status')
        self.assertContains(resp, 'slam_map.js')
        self.assertContains(resp, 'pose_name')

    def test_navigation_shows_nav_feedback(self):
        # Live NavigateToPose feedback tiles (distance / ETA / recoveries).
        resp = self.client.get(reverse('navigation'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'nav-distance-remaining')
        self.assertContains(resp, 'nav-eta')
        self.assertContains(resp, 'nav-recoveries')

    def test_pose_message_updates_current_pose(self):
        # base/robot_pose (map-frame PoseStamped) drives the Position tile and
        # the pose used for saving; quaternion is converted to a yaw angle.
        import json
        import math
        from django_project import mqtt_client as mc

        class _Msg:
            def __init__(self, payload):
                self.payload = payload.encode()

        # yaw = +90 deg -> quaternion z = w = sin/cos(45 deg)
        mc.on_pose_message(None, None, _Msg(json.dumps({
            "pose": {
                "position": {"x": 2.0, "y": -1.0},
                "orientation": {"x": 0.0, "y": 0.0, "z": 0.70710678, "w": 0.70710678},
            }
        })))
        cp = mc.get_current_pose()
        self.assertAlmostEqual(cp['position']['x'], 2.0)
        self.assertAlmostEqual(cp['position']['y'], -1.0)
        self.assertAlmostEqual(cp['orientation']['z'], math.pi / 2, places=4)

    def test_navigation_suggests_pose_name(self):
        # Empty DB -> the form suggests "Pose 1" as placeholder.
        resp = self.client.get(reverse('navigation'))
        self.assertContains(resp, 'placeholder="Pose 1"')

    def test_save_pose_autoname_and_mapid(self):
        from .models import RobotPose
        from django_project.mqtt_client import get_map_id
        # Empty name -> auto "Pose 1", with map_id captured from config.
        resp = self.client.post(reverse('handle_button'),
                                {'button_type': 'save_pose', 'pose_name': ''})
        # After saving, stay on the navigation page (not teleop/button_page).
        self.assertRedirects(resp, reverse('navigation'))
        self.assertEqual(RobotPose.objects.count(), 1)
        pose = RobotPose.objects.first()
        self.assertEqual(pose.name, 'Pose 1')
        self.assertEqual(pose.map_id, get_map_id())
        self.assertIsNotNone(pose.created_at)
        # Next empty save -> "Pose 2" (skips used names).
        self.client.post(reverse('handle_button'),
                         {'button_type': 'save_pose', 'pose_name': '   '})
        self.assertTrue(RobotPose.objects.filter(name='Pose 2').exists())
        # Explicit name is honoured.
        self.client.post(reverse('handle_button'),
                         {'button_type': 'save_pose', 'pose_name': 'Dock'})
        self.assertTrue(RobotPose.objects.filter(name='Dock').exists())

    def test_navigate_to_pose_sends_saved_pose(self):
        from .models import RobotPose
        from django_project.mqtt_client import get_map_id
        pose = RobotPose.objects.create(name='Dock', position_x=1.0, position_y=-2.0,
                                        orientation_z=1.57, map_id=get_map_id())
        with mock.patch('amr_control.views.send_move_base_goal', return_value=True) as goal:
            resp = self.client.post(reverse('handle_button'),
                                    {'button_type': 'navigate_to_pose', 'pose_id': pose.id})
        self.assertRedirects(resp, reverse('navigation'))
        goal.assert_called_once_with(position_x=1.0, position_y=-2.0, orientation_z=1.57)

    def test_navigate_to_pose_refuses_pose_from_other_map(self):
        from .models import RobotPose
        pose = RobotPose.objects.create(name='Old', position_x=1.0, position_y=1.0,
                                        orientation_z=0.0, map_id='some_other_map')
        with mock.patch('amr_control.views.send_move_base_goal', return_value=True) as goal:
            resp = self.client.post(reverse('handle_button'),
                                    {'button_type': 'navigate_to_pose', 'pose_id': pose.id},
                                    follow=True)
        goal.assert_not_called()
        self.assertContains(resp, 'some_other_map')

    def test_logs_page_renders(self):
        resp = self.client.get(reverse('logs'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'docker-logs')

    def test_joystick_cmd_clamps(self):
        with mock.patch('amr_control.views.send_movement_command', return_value=True) as send_cmd:
            resp = self.client.post(
                reverse('joystick_cmd'),
                data='{"linear_x":5.0,"linear_y":-9.9,"angular_z":99}',
                content_type='application/json',
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data['status'], 'success')
            self.assertEqual(data['sent']['linear_x'], 0.31)
            self.assertEqual(data['sent']['linear_y'], -0.3)
            self.assertEqual(data['sent']['angular_z'], 0.8)
            send_cmd.assert_called_once_with(linear_x=0.31, linear_y=-0.3, angular_z=0.8)

    def test_get_map_view_returns_json(self):
        resp = self.client.get(reverse('get_map'))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn('width', data)
        self.assertIn('height', data)
        self.assertIn('obstacles', data)

    def test_mqtt_stream_view_sse(self):
        resp = self.client.get(reverse('mqtt_stream'))
        # StreamingHttpResponse does not evaluate content immediately
        self.assertEqual(resp.status_code, 200)
        ct = resp.get('Content-Type', '')
        self.assertIn('text/event-stream', ct)

    def test_shutdown_requires_post(self):
        # GET should be method not allowed
        resp = self.client.get(reverse('shutdown_pi'))
        self.assertEqual(resp.status_code, 405)

    def test_shutdown_post_ajax_success(self):
        # Simulate connected MQTT and successful publish
        class PubResult:
            rc = 0
        with mock.patch('amr_control.views.get_connection_status', return_value=True), \
             mock.patch('amr_control.views.mqtt_client.publish', return_value=PubResult()):
            resp = self.client.post(reverse('shutdown_pi'), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data['status'], 'success')
            self.assertIn('Shutdown request sent via MQTT', data['message'])

    def test_reset_estop_ajax(self):
        with mock.patch('amr_control.views.send_robot_command', return_value=True) as send_cmd:
            resp = self.client.post(
                reverse('handle_button'),
                data={'button_type': 'button3'},
                HTTP_X_REQUESTED_WITH='XMLHttpRequest'
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data['status'], 'success')
            self.assertIn('Reset sent', data['message'])
            send_cmd.assert_called_once_with('reset')

    def test_legacy_movement_buttons_removed(self):
        # The one-shot move_* buttons were unused by the UI; only the joystick
        # (clamped, continuous) can drive.
        with mock.patch('amr_control.views.send_movement_command') as send_cmd:
            resp = self.client.post(reverse('handle_button'),
                                    data={'button_type': 'move_forward'},
                                    HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertEqual(resp.status_code, 400)
            send_cmd.assert_not_called()

    def test_teleop_stop_and_navbar_have_estop(self):
        resp = self.client.get(reverse('teleop'))
        self.assertContains(resp, 'data-estop')          # navbar E-STOP
        self.assertContains(resp, 'id="estop-reset-btn"')  # reset in the banner
        self.assertContains(resp, reverse('estop'))


class SecurityTests(TestCase):
    """Login gate, CSRF and the login-free emergency stop."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user(username='op', password='pw12345')
        _isolate_audit_log(self)

    def _csrf_client(self, login=False):
        """Client that enforces CSRF like a browser; returns (client, token)."""
        c = Client(enforce_csrf_checks=True)
        if login:
            c.force_login(self.user)
        c.get(reverse('login'))  # login page sets the csrftoken cookie
        return c, c.cookies['csrftoken'].value

    def test_pages_require_login(self):
        for name in ('teleop', 'mission', 'navigation', 'logs'):
            resp = Client().get(reverse(name))
            self.assertEqual(resp.status_code, 302, name)
            self.assertIn(reverse('login'), resp.url)

    def test_api_without_login_gets_401_not_redirect(self):
        with mock.patch('amr_control.views.send_movement_command') as send_cmd:
            resp = Client().post(reverse('joystick_cmd'), data='{"linear_x":0.2}',
                                 content_type='application/json')
        self.assertEqual(resp.status_code, 401)
        self.assertTrue(resp.json()['login_required'])
        send_cmd.assert_not_called()
        for name in ('shutdown_pi', 'restart_pi', 'handle_button'):
            resp = Client().post(reverse(name), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertEqual(resp.status_code, 401, name)
        resp = Client().get(reverse('mqtt_stream'), HTTP_ACCEPT='text/event-stream')
        self.assertEqual(resp.status_code, 401)

    def test_joystick_cmd_rejects_cross_site_post(self):
        # Logged in, but no CSRF token (what a foreign page could send).
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        with mock.patch('amr_control.views.send_movement_command') as send_cmd:
            resp = c.post(reverse('joystick_cmd'), data='{"linear_x":0.2}',
                          content_type='text/plain')
        self.assertEqual(resp.status_code, 403)
        send_cmd.assert_not_called()

    def test_joystick_cmd_with_csrf_token_drives(self):
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_movement_command', return_value=True) as send_cmd:
            resp = c.post(reverse('joystick_cmd'), data='{"linear_x":0.2}',
                          content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 200)
        send_cmd.assert_called_once_with(linear_x=0.2, linear_y=0.0, angular_z=0.0)

    def test_estop_works_without_login(self):
        c, token = self._csrf_client(login=False)
        with mock.patch('amr_control.views.send_movement_command', return_value=True) as zero, \
             mock.patch('amr_control.views.send_robot_command', return_value=True) as cmd:
            resp = c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token,
                          HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'success')
        zero.assert_called_once_with(linear_x=0.0, linear_y=0.0, angular_z=0.0)
        cmd.assert_called_once_with('emergency_stop')

    def test_estop_needs_csrf_token(self):
        c = Client(enforce_csrf_checks=True)
        with mock.patch('amr_control.views.send_robot_command') as cmd:
            resp = c.post(reverse('estop'))
        self.assertEqual(resp.status_code, 403)
        cmd.assert_not_called()

    def test_estop_reports_failure_when_not_sent(self):
        c, token = self._csrf_client()
        with mock.patch('amr_control.views.send_movement_command', return_value=False), \
             mock.patch('amr_control.views.send_robot_command', return_value=False):
            resp = c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['status'], 'error')

    def test_estop_page_is_reachable_logged_out(self):
        # The login page carries the navbar E-STOP button.
        resp = Client().get(reverse('login'))
        self.assertContains(resp, 'data-estop')
        self.assertNotContains(resp, 'id="estop-reset-btn"')

    def test_docker_logs_ignores_container_param_and_kills_child(self):
        c = Client()
        c.force_login(self.user)
        proc = mock.MagicMock()
        proc.stdout = iter(['line1\n'])
        proc.poll.return_value = None
        with mock.patch('amr_control.views.subprocess.Popen', return_value=proc) as popen:
            resp = c.get(reverse('docker_logs') + '?container=mosquitto&tail=99999')
            first = next(iter(resp.streaming_content))
            resp.close()
        self.assertIn(b'line1', first)
        args = popen.call_args[0][0]
        from django_project import mqtt_client as mc
        self.assertEqual(args[-1], mc.DOCKER_LOG_CONTAINER)
        self.assertNotIn('mosquitto', args)
        self.assertEqual(args[args.index('--tail') + 1], '1000')
        proc.terminate.assert_called_once()


class EstopResetAuditTests(TestCase):
    """E-stop and reset are audited with the user; reset needs a login."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user(username='alice', password='pw12345')
        self.audit = _isolate_audit_log(self)

    def _audit_lines(self):
        try:
            with open(self.audit) as f:
                return [line.rstrip('\n').split('\t') for line in f]
        except FileNotFoundError:
            return []

    def _csrf_client(self, login):
        c = Client(enforce_csrf_checks=True)
        if login:
            c.force_login(self.user)
        c.get(reverse('login'))
        return c, c.cookies['csrftoken'].value

    def test_reset_without_login_is_refused_and_not_sent(self):
        c, token = self._csrf_client(login=False)
        with mock.patch('amr_control.views.send_robot_command') as cmd:
            resp = c.post(reverse('handle_button'), data={'button_type': 'button3'},
                          HTTP_X_CSRFTOKEN=token, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(resp.status_code, 401)
        cmd.assert_not_called()

    def test_reset_view_checks_login_itself(self):
        # Defence in depth: even without the login middleware no anonymous reset.
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory
        from amr_control import views
        request = RequestFactory().post('/handle_button/', {'button_type': 'button3'})
        request.user = AnonymousUser()
        with mock.patch('amr_control.views.send_robot_command') as cmd:
            resp = views.button3_action(request)
        self.assertEqual(resp.status_code, 401)
        cmd.assert_not_called()
        self.assertEqual(self._audit_lines()[-1][1:],
                         ['anonymous', 'e_stop_reset', 'refused: not logged in'])

    def test_reset_is_audited_with_the_user(self):
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_robot_command', return_value=True) as cmd:
            resp = c.post(reverse('handle_button'), data={'button_type': 'button3'},
                          HTTP_X_CSRFTOKEN=token, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(resp.status_code, 200)
        cmd.assert_called_once_with('reset')
        self.assertIn('standing still', resp.json()['message'])
        self.assertEqual(self._audit_lines()[-1][1:], ['alice', 'e_stop_reset', 'sent'])

    def test_failed_reset_is_audited(self):
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_robot_command', return_value=False):
            c.post(reverse('handle_button'), data={'button_type': 'button3'},
                   HTTP_X_CSRFTOKEN=token, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(self._audit_lines()[-1][1:],
                         ['alice', 'e_stop_reset', 'not sent (MQTT not connected)'])

    def test_estop_without_login_is_audited_as_anonymous(self):
        c, token = self._csrf_client(login=False)
        with mock.patch('amr_control.views.send_movement_command', return_value=True), \
             mock.patch('amr_control.views.send_robot_command', return_value=True):
            resp = c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._audit_lines()[-1][1:], ['anonymous', 'e_stop', 'sent'])

    def test_estop_is_audited_with_the_user(self):
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_movement_command', return_value=True), \
             mock.patch('amr_control.views.send_robot_command', return_value=False):
            resp = c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(self._audit_lines()[-1][1:],
                         ['alice', 'e_stop', 'not sent (MQTT not connected)'])

    def test_estop_via_mission_button_is_audited(self):
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_robot_command', return_value=True):
            c.post(reverse('handle_button'), data={'button_type': 'button2'},
                   HTTP_X_CSRFTOKEN=token, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(self._audit_lines()[-1][1:], ['alice', 'e_stop', 'sent'])

    def test_audit_entry_has_a_timestamp(self):
        from datetime import datetime
        c, token = self._csrf_client(login=True)
        with mock.patch('amr_control.views.send_movement_command', return_value=True), \
             mock.patch('amr_control.views.send_robot_command', return_value=True):
            c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token)
        datetime.fromisoformat(self._audit_lines()[-1][0])

    def test_unwritable_audit_log_does_not_block_the_estop(self):
        from amr_control import views
        c, token = self._csrf_client(login=False)
        with mock.patch.object(views, 'AUDIT_LOG', '/nonexistent/dir/audit.log'), \
             mock.patch('amr_control.views.send_movement_command', return_value=True), \
             mock.patch('amr_control.views.send_robot_command', return_value=True) as cmd:
            resp = c.post(reverse('estop'), HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 200)
        cmd.assert_called_once_with('emergency_stop')

    def test_pages_explain_that_reset_needs_standstill(self):
        c = Client()
        c.force_login(self.user)
        resp = c.get(reverse('mission'))
        self.assertContains(resp, 'id="reset-hint"')
        self.assertContains(resp, 'standing still')
        # Shared reset handler that watches robot_state and reports a refusal.
        self.assertContains(resp, 'window.amrResetEstop')
        self.assertContains(resp, 'Robot did NOT clear the e-stop')


class JoystickInteractionTests(TestCase):
    """Configured limits in the page, diff-drive lock, out-of-order drop."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        from amr_control import views
        views._joy_last_seq.clear()
        self.client = Client()
        self.client.force_login(get_user_model().objects.create_user('joy', 'pw12345'))

    def _post(self, body):
        import json
        return self.client.post(reverse('joystick_cmd'), data=json.dumps(body),
                                content_type='application/json')

    def test_teleop_page_carries_configured_limits(self):
        from django_project import mqtt_client as mc
        with mock.patch.dict(mc.LIMITS, {'max_linear_x': 0.25, 'max_angular_z': 0.6}):
            resp = self.client.get(reverse('teleop'))
        self.assertContains(resp, 'data-max-linear-x="0.250000"')
        self.assertContains(resp, 'data-max-angular-z="0.600000"')

    def test_diff_drive_never_strafes(self):
        from django_project import mqtt_client as mc
        with mock.patch.object(mc, 'DRIVE_TYPE', 'diff'), \
             mock.patch('amr_control.views.send_movement_command', return_value=True) as send:
            page = self.client.get(reverse('teleop'))
            resp = self._post({'linear_x': 0.1, 'linear_y': 0.2, 'angular_z': 0.0})
        self.assertContains(page, 'data-max-linear-y="0.000000"')
        self.assertContains(page, 'data-drive-type="diff"')
        self.assertEqual(resp.json()['sent']['linear_y'], 0.0)
        send.assert_called_once_with(linear_x=0.1, linear_y=0.0, angular_z=0.0)

    def test_delayed_older_command_is_dropped_but_zero_always_sent(self):
        with mock.patch('amr_control.views.send_movement_command', return_value=True) as send:
            self._post({'sid': 'a', 'seq': 5, 'linear_x': 0.0})          # release (zero)
            late = self._post({'sid': 'a', 'seq': 4, 'linear_x': 0.2})   # delayed older move
            zero_again = self._post({'sid': 'a', 'seq': 3, 'linear_x': 0.0})
            newer = self._post({'sid': 'a', 'seq': 6, 'linear_x': 0.2})
            other_page = self._post({'sid': 'b', 'seq': 1, 'linear_x': 0.1})
        self.assertEqual(late.json()['status'], 'stale')
        self.assertEqual(zero_again.json()['status'], 'success')
        self.assertEqual(newer.json()['status'], 'success')
        self.assertEqual(other_page.json()['status'], 'success')
        sent_x = [c.kwargs['linear_x'] for c in send.call_args_list]
        self.assertEqual(sent_x, [0.0, 0.0, 0.2, 0.1])

    def test_commands_without_seq_still_work(self):
        with mock.patch('amr_control.views.send_movement_command', return_value=True) as send:
            self._post({'linear_x': 0.1})
            self._post({'linear_x': 0.1})
        self.assertEqual(send.call_count, 2)


class SettingsTests(TestCase):
    def test_secret_key_generated_and_persisted(self):
        import importlib, os, tempfile
        from django_project import settings as st
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.dict(os.environ, {'DJANGO_DATA_DIR': d}, clear=False):
            os.environ.pop('DJANGO_SECRET_KEY', None)
            k1 = importlib.reload(st).SECRET_KEY
            k2 = importlib.reload(st).SECRET_KEY
            self.assertEqual(k1, k2)
            self.assertGreater(len(k1), 40)
            self.assertNotIn('django-insecure', k1)
            self.assertEqual(st.DATABASES['default']['NAME'].parent.as_posix(), d)
        importlib.reload(st)

    def test_debug_off_by_default(self):
        import importlib, os
        from django_project import settings as st
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('DJANGO_DEBUG', None)
            self.assertFalse(importlib.reload(st).DEBUG)
        importlib.reload(st)


class ContainerNameTests(TestCase):
    """ROS container names follow identity.robot (compose: ${ROBOT}-hardware)."""

    def _yaml(self, text):
        import os, tempfile
        from django_project import robot_config as rc
        f = tempfile.NamedTemporaryFile('w', suffix='.yaml', delete=False)
        f.write(text); f.close()
        self.addCleanup(os.unlink, f.name)
        old = rc.ROBOT_CONFIG_PATH
        rc.ROBOT_CONFIG_PATH = f.name
        self.addCleanup(setattr, rc, 'ROBOT_CONFIG_PATH', old)

    def test_versions_use_robot_type(self):
        from amr_control import versions
        self._yaml("identity: {robot: cmexamini, instance: cmexamini-001}\n")
        names = dict(versions.service_containers())
        self.assertEqual(names['hardware'], 'cmexamini-hardware')
        self.assertEqual(names['nav'], 'cmexamini-nav')
        self.assertEqual(names['webapp'], 'cmexa-webapp')

    def test_robot_type_fallbacks(self):
        import os
        from django_project import robot_config as rc
        self._yaml("identity: {robot: 'bad name; rm'}\n")
        with mock.patch.dict(os.environ, {'ROBOT': 'cmexamini'}):
            self.assertEqual(rc.robot_type(), 'cmexamini')
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('ROBOT', None)
            self.assertEqual(rc.robot_type(), 'cmexaiii')

    def test_log_container_follows_robot_yaml(self):
        from django_project import mqtt_client as m
        cfg = {'mqtt': {}, 'topics': {}, 'limits': {}, 'velocities': {}, 'map': {},
               'docker_log_container': 'cmexaiii-hardware'}
        m._apply_robot_yaml_data(cfg, {'identity': {'robot': 'cmexamini', 'instance': 'cmexamini-007'}})
        self.assertEqual(cfg['docker_log_container'], 'cmexamini-hardware')
        m._apply_robot_yaml_data(cfg, {'identity': {'robot': 'cmexamini'},
                                       'control': {'docker_log_container': 'custom'}})
        self.assertEqual(cfg['docker_log_container'], 'custom')


class ConfigPageTests(TestCase):
    """Phase 2 config page: login gate, render, and save-to-robot.yaml."""

    def setUp(self):
        import tempfile
        from django.contrib.auth import get_user_model
        from django_project import robot_config as rc
        self.rc = rc
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='op', password='pw12345')
        self.tmp = tempfile.NamedTemporaryFile('w', suffix='.yaml', delete=False)
        self.tmp.write(
            "identity: {robot: cmexaiii, instance: cmexaiii-001, name: X}\n"
            "ros: {domain_id: 12, nav_launch: cmexaiii_nav_mapping.launch.py}\n"
            "control: {drive_type: mecanum, limits: {max_linear_x: 0.31}, velocities: {forward: 0.2}}\n"
            "map: {map_id: cmexaiii_house, width: 20}\n")
        self.tmp.close()
        self._old_path = rc.ROBOT_CONFIG_PATH
        rc.ROBOT_CONFIG_PATH = self.tmp.name

    def tearDown(self):
        import os
        self.rc.ROBOT_CONFIG_PATH = self._old_path
        os.unlink(self.tmp.name)

    def test_config_requires_login(self):
        resp = self.client.get(reverse('config'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp.url)

    def test_config_renders_for_operator(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('config'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Robot configuration')
        self.assertContains(resp, 'cmexaiii-001')

    def test_config_save_updates_yaml(self):
        import yaml
        self.client.force_login(self.user)
        resp = self.client.post(reverse('config'), {
            'identity__robot': 'cmexamini', 'identity__instance': 'cmexamini-001',
            'identity__name': 'Mini', 'ros__domain_id': '13', 'nav_mode': 'localization',
            'control__drive_type': 'diff', 'control__limits__max_linear_x': '0.3',
            'control__velocities__forward': '0.25', 'map__map_id': 'cmexamini_house',
            'map__width': '20',
        })
        self.assertEqual(resp.status_code, 302)
        data = yaml.safe_load(open(self.tmp.name))
        self.assertEqual(data['identity']['robot'], 'cmexamini')
        self.assertEqual(data['ros']['domain_id'], 13)
        self.assertEqual(data['ros']['nav_launch'], 'cmexamini_nav_localization.launch.py')
        self.assertEqual(data['control']['drive_type'], 'diff')


class ConfigValidationTests(ConfigPageTests):
    """Allow-list on the config page: nothing unsafe reaches robot.yaml."""

    VALID = {
        'identity__robot': 'cmexamini', 'identity__instance': 'cmexamini-002',
        'identity__name': 'Mini #2', 'ros__domain_id': '13', 'nav_mode': 'mapping',
        'control__drive_type': 'diff', 'control__limits__max_linear_x': '0.3',
        'map__map_id': 'cmexamini_house', 'map__width': '20',
    }

    def _post(self, **changes):
        self.client.force_login(self.user)
        before = open(self.tmp.name).read()
        resp = self.client.post(reverse('config'), {**self.VALID, **changes}, follow=True)
        return resp, before, open(self.tmp.name).read()

    def assert_refused(self, text, **changes):
        resp, before, after = self._post(**changes)
        self.assertEqual(after, before, "robot.yaml must not be written")
        self.assertContains(resp, text)
        self.assertContains(resp, 'Nothing was saved.')

    def test_valid_values_are_saved(self):
        resp, before, after = self._post(identity__robot='cmexa', identity__instance='cmexa-001',
                                         ros__domain_id='101')
        self.assertNotEqual(after, before)
        self.assertIn('cmexa-001', after)

    def test_shell_injection_in_instance_refused(self):
        for bad in ('x$(reboot)', 'a;b', 'a b', 'Mini-1', '-lead', 'a' * 64, 'a\nROBOT=x', ''):
            with self.subTest(bad=bad):
                if bad == '':
                    continue   # empty is allowed: render_config uses <robot>-001
                self.assert_refused('Instance id may only contain', identity__instance=bad)

    def test_unknown_robot_type_refused(self):
        self.assert_refused('Robot type must be one of', identity__robot='cmexaiii;id')

    def test_domain_id_out_of_range_refused(self):
        for bad in ('102', '-1', '232'):
            with self.subTest(bad=bad):
                self.assert_refused('ROS domain id must be a whole number', ros__domain_id=bad)

    def test_non_integer_and_non_finite_numbers_refused(self):
        self.assert_refused('Invalid values for: ros.domain_id', ros__domain_id='12.5')
        self.assert_refused('Invalid values for: ros.domain_id', ros__domain_id='inf')
        self.assert_refused('Invalid values for: control.limits.max_linear_x',
                            control__limits__max_linear_x='inf')
        self.assert_refused('Invalid values for: control.limits.max_linear_x',
                            control__limits__max_linear_x='nan')

    def test_display_name_rules(self):
        self.assert_refused('must not contain control characters',
                            identity__name='Mini\nROBOT=evil')
        self.assert_refused('at most 64 characters', identity__name='x' * 65)
        resp, before, after = self._post(identity__name='Mini "#2" $(no) `shell`')
        self.assertNotEqual(after, before)   # free text is fine; quoting is render_config's job

    def test_map_id_and_drive_type_refused(self):
        self.assert_refused('Map id may only contain', map__map_id='../etc')
        self.assert_refused('Drive type must be one of', control__drive_type='tank')

    def test_invalid_value_already_in_file_blocks_save(self):
        with open(self.tmp.name, 'a') as f:
            f.write("hardware: {brickd_lan: 'yes'}\n")
        self.assert_refused('hardware.brickd_lan must be true or false')


class RobotConfigValidateTests(TestCase):
    """robot_config.validate() unit checks (same rules as render_config.validate)."""

    def setUp(self):
        from django_project import robot_config as rc
        self.rc = rc

    def test_skeleton_is_valid(self):
        self.assertEqual(self.rc.validate(self.rc._skeleton()), [])

    def test_optional_fields(self):
        cfg = self.rc._skeleton()
        cfg['ros']['discovery_range'] = 'SUBNET'
        cfg['hardware'] = {'brickd_lan': True}
        self.assertEqual(self.rc.validate(cfg), [])
        cfg['ros']['discovery_range'] = 'subnet'
        cfg['hardware']['brickd_lan'] = 'true'
        self.assertEqual(len(self.rc.validate(cfg)), 2)

    def test_domain_id_must_be_int(self):
        cfg = self.rc._skeleton()
        for bad in (True, '12', 12.0, '', 102):
            with self.subTest(bad=bad):
                cfg['ros']['domain_id'] = bad
                self.assertEqual(len(self.rc.validate(cfg)), 1)

    def test_nav_launch_and_nav_map(self):
        cfg = self.rc._skeleton()
        cfg['ros']['nav_launch'] = 'cmexaiii_nav_x.launch.py; reboot'
        cfg['ros']['nav_map'] = 'a b'
        self.assertEqual(len(self.rc.validate(cfg)), 2)

    def test_skeleton_has_no_fleet_broker(self):
        self.assertEqual(self.rc._skeleton()['mqtt']['remote_broker'], '')

    def test_remote_broker(self):
        # Same rules as cmexa_install render_config (documentation addresses).
        cfg = self.rc._skeleton()
        for good in ('fleet.example.org:1883', '192.0.2.10', '192.0.2.10:65535', 'broker',
                     '', None):
            with self.subTest(good=good):
                cfg['mqtt']['remote_broker'] = good
                self.assertEqual(self.rc.validate(cfg), [])
        for bad in ('192.0.2.300', '192.0.2', 'host:0', 'host:65536', 'host:01', 'host:',
                    ':1883', '-host', 'a..b', 'a b', 'host;reboot', 'host\n', '$(id)',
                    '[2001:db8::1]:1883', 1883, True):
            with self.subTest(bad=bad):
                cfg['mqtt']['remote_broker'] = bad
                problems = self.rc.validate(cfg)
                self.assertEqual(len(problems), 1)
                self.assertTrue(problems[0].startswith('mqtt.remote_broker'))

    def test_dds_peers(self):
        cfg = self.rc._skeleton()
        for good in (['192.0.2.20'], ['a', 'b.example.org'], [], None, ['x'] * 16):
            with self.subTest(good=good):
                cfg['ros']['dds_peers'] = good
                self.assertEqual(self.rc.validate(cfg), [])
        for bad in ('192.0.2.20', ['192.0.2.20:7400'], ['a b'], ['a,b'], ['$(id)'], [7],
                    ['192.0.2.256'], ['x'] * 17, {'a': 1}):
            with self.subTest(bad=bad):
                cfg['ros']['dds_peers'] = bad
                problems = self.rc.validate(cfg)
                self.assertEqual(len(problems), 1)
                self.assertTrue(problems[0].startswith('ros.dds_peers'))

    def test_render_warnings_parsed(self):
        from amr_control import views
        stderr = ("WARNING: no fleet broker configured (mqtt.remote_broker) — fleet bridge "
                  "disabled.\n    Set mqtt.remote_broker: <host>[:port] in robot.yaml and "
                  "redeploy.\nsomething else\n")
        self.assertEqual(views._render_warnings(stderr), [
            "WARNING: no fleet broker configured (mqtt.remote_broker) — fleet bridge "
            "disabled. Set mqtt.remote_broker: <host>[:port] in robot.yaml and redeploy."])
        self.assertEqual(views._render_warnings(''), [])


class ConfigApplyTests(TestCase):
    """Phase 3: apply endpoint auth/guard + runtime live-reload on save."""

    def setUp(self):
        import tempfile, os
        from django.contrib.auth import get_user_model
        from django_project import robot_config as rc
        self.os, self.rc = os, rc
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='op2', password='pw12345')
        self.tmp = tempfile.NamedTemporaryFile('w', suffix='.yaml', delete=False)
        self.tmp.write("identity: {robot: cmexaiii, instance: cmexaiii-001, name: X}\n"
                       "control: {limits: {max_linear_x: 0.31}}\n")
        self.tmp.close()
        self._old_path = rc.ROBOT_CONFIG_PATH
        rc.ROBOT_CONFIG_PATH = self.tmp.name
        self._old_env = os.environ.get('ROBOT_CONFIG_FILE')
        os.environ['ROBOT_CONFIG_FILE'] = self.tmp.name

    def tearDown(self):
        self.rc.ROBOT_CONFIG_PATH = self._old_path
        if self._old_env is None:
            self.os.environ.pop('ROBOT_CONFIG_FILE', None)
        else:
            self.os.environ['ROBOT_CONFIG_FILE'] = self._old_env
        self.os.unlink(self.tmp.name)
        # reload_runtime_config mutates module globals; reset them from the
        # restored environment so state doesn't leak into other tests.
        from django_project import mqtt_client as m
        m.reload_runtime_config()

    def test_apply_requires_login(self):
        resp = self.client.post(reverse('config_apply'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp.url)

    def test_apply_no_ops_without_deploy_dir(self):
        # DEPLOY_DIR unset in tests -> graceful redirect, no docker calls, no crash.
        self.client.force_login(self.user)
        resp = self.client.post(reverse('config_apply'))
        self.assertEqual(resp.status_code, 302)

    def test_runtime_save_applies_live(self):
        from django_project import mqtt_client as m
        self.client.force_login(self.user)
        self.client.post(reverse('config'), {'control__limits__max_linear_x': '0.22'})
        self.assertAlmostEqual(m.LIMITS.get('max_linear_x'), 0.22)


class MapTests(TestCase):
    """Saving and loading maps, and keeping poses on the map they belong to."""

    STATUS = {
        'mode': 'mapping', 'map_id': 'mapping-1', 'map_name': '', 'map_available': True,
        'saving': False, 'last_result': None,
        'maps': [{'name': 'hall', 'saved_at': '2026-12-10T12:00:00', 'session': 'mapping-0'}],
    }

    def setUp(self):
        import os
        import shutil
        import tempfile
        from django.contrib.auth import get_user_model
        from amr_control import views
        from django_project import mqtt_client as mc
        from django_project import robot_config as rc
        self.os, self.mc = os, mc
        self.user = get_user_model().objects.create_user(username='mapper', password='pw12345')
        self.client.force_login(self.user)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.yaml = os.path.join(self.dir, 'robot.yaml')
        with open(self.yaml, 'w') as f:
            f.write("identity: {robot: cmexamini}\n"
                    "ros: {domain_id: 13, nav_launch: cmexamini_nav_mapping.launch.py}\n")
        for target, name, value in (
                (rc, 'ROBOT_CONFIG_PATH', self.yaml), (views, 'DEPLOY_DIR', self.dir),
                (views, 'AUDIT_LOG', os.path.join(self.dir, 'audit.log')),
                (mc, 'current_map_status', None), (mc, '_last_seen', {}),
                (mc, 'current_nav_status', 'idle'),
                (mc, 'current_velocity', {'x': 0.0, 'y': 0.0, 'z': 0.0})):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.calls = []
        self.compose_rc, self.env_map, self.env_quote = 0, None, "'"
        p = mock.patch('amr_control.views.subprocess.run', side_effect=self._run)
        p.start()
        self.addCleanup(p.stop)

    def _run(self, cmd, **kwargs):
        self.calls.append(cmd)
        if 'scripts/render_config.py' in cmd:
            import yaml
            with open(self.yaml) as f:
                name = self.env_map or yaml.safe_load(f)['ros'].get('nav_map', '')
            with open(self.os.path.join(self.dir, '.compose.env'), 'w') as f:
                q = self.env_quote
                f.write(f'ROBOT={q}cmexamini{q}\nNAV_MAP={q}{name}{q}\n')
            return mock.Mock(returncode=0, stdout='', stderr='')
        return mock.Mock(returncode=self.compose_rc, stdout='', stderr='boom')

    def _status(self, **changes):
        import json
        payload = json.dumps({'data': json.dumps({**self.STATUS, **changes})}).encode()
        self.mc.on_map_status_message(None, None, mock.Mock(payload=payload))

    def _standing(self):
        import time
        self.mc._last_seen['odometry'] = time.time()

    def _config(self):
        import yaml
        with open(self.yaml) as f:
            return yaml.safe_load(f)

    def _post(self, url, **data):
        return self.client.post(reverse(url), data, follow=True)

    def _age_status(self):
        self.mc._last_seen['map_status'] -= 60

    # status
    def test_status_endpoint(self):
        self.assertEqual(self.client.get(reverse('maps_status')).json(), {'available': False})
        self._status()
        data = self.client.get(reverse('maps_status')).json()
        self.assertTrue(data['available'])
        self.assertEqual(data['maps'][0]['name'], 'hall')
        self._age_status()
        self.assertEqual(self.client.get(reverse('maps_status')).json(), {'available': False})

    def test_bad_status_is_ignored(self):
        for payload in (b'x', b'{}', b'{"data": "x"}', b'{"data": "[]"}', b'{"data": 3}', b'[]'):
            self.mc.on_map_status_message(None, None, mock.Mock(payload=payload))
        self.assertIsNone(self.mc.get_map_status())

    def test_endpoints_need_login_and_post(self):
        for url in ('map_save', 'map_load', 'map_new'):
            self.assertEqual(self.client.get(reverse(url)).status_code, 405)
        self.client.logout()
        for url in ('map_save', 'map_load', 'map_new'):
            self.assertIn('/accounts/login/', self.client.post(reverse(url)).url)
        self.assertEqual(self.client.get(reverse('maps_status')).status_code, 302)

    def test_page_has_maps_card(self):
        resp = self.client.get(reverse('navigation'))
        self.assertContains(resp, 'maps-card')
        self.assertContains(resp, 'maps.js')

    # save
    def test_save_sends_command(self):
        self._status()
        with mock.patch('django_project.mqtt_client.send_map_save', return_value=True) as send:
            resp = self._post('map_save', map_name='hall_2')
        name, command_id = send.call_args.args
        self.assertEqual(name, 'hall_2')
        # The page shows the result of this save, once.
        self.assertContains(resp, f'data-save-id="{command_id}"')
        self.assertContains(self.client.get(reverse('navigation')), 'data-save-id=""')

    def test_save_payload(self):
        import json
        with mock.patch.object(self.mc, 'is_connected', True), \
                mock.patch.object(self.mc.mqtt_client, 'publish',
                                  return_value=mock.Mock(rc=0)) as publish:
            self.assertTrue(self.mc.send_map_save('hall_2', 'abc'))
        topic, payload = publish.call_args.args
        self.assertTrue(topic.endswith('/map/command'), topic)
        self.assertEqual(json.loads(json.loads(payload)['data']),
                         {'id': 'abc', 'action': 'save', 'name': 'hall_2', 'navigate': False})

    def test_save_refused(self):
        from .models import RobotPose
        RobotPose.objects.create(name='P', position_x=0, position_y=0, orientation_z=0,
                                 map_id='deleted_map')
        with mock.patch('django_project.mqtt_client.send_map_save') as send:
            self._post('map_save', map_name='x')          # nav not running
            self._status()
            for name in ('', '../x', 'a b', 'hall', 'deleted_map'):
                self._post('map_save', map_name=name)
            self._status(mode='localization')
            self._post('map_save', map_name='x')
        send.assert_not_called()

    # save & navigate
    def _save_and_navigate(self, result, name='hall_2'):
        def send(name, command_id, navigate=False):
            self.sent = (name, navigate)
            if result is not None:
                self._status(last_result={'id': command_id, 'name': name, **result})
            return True
        self.sent = None
        with mock.patch('django_project.mqtt_client.send_map_save', side_effect=send), \
                mock.patch('amr_control.views.MAP_SAVE_WAIT_S', 0.3):
            return self._post('map_save', map_name=name, then='navigate')

    def test_save_and_navigate(self):
        self._status()
        self._standing()
        resp = self._save_and_navigate({'ok': True, 'start_pose': True})
        self.assertEqual(self.sent, ('hall_2', True))
        self.assertContains(resp, 'navigation is restarting')
        ros = self._config()['ros']
        self.assertEqual(ros['nav_map'], 'hall_2')
        self.assertEqual(ros['nav_launch'], 'cmexamini_nav_localization.launch.py')

    def test_save_and_navigate_stays_mapping_if_anything_is_missing(self):
        self._status()
        self._standing()
        for result in (None, {'ok': False, 'message': 'disk full'},
                       {'ok': True, 'start_pose': False}, {'ok': True}):
            self._save_and_navigate(result)
            self.assertIsNotNone(self.sent)
        # The result of another save is not ours.
        self._status(last_result={'id': 'other', 'ok': True, 'start_pose': True})
        self._save_and_navigate(None)
        self.assertEqual(self.calls, [])
        self._assert_not_switched()

    def test_save_and_navigate_needs_a_standing_robot(self):
        self._status()
        self._standing()
        self.mc.current_velocity['x'] = 0.2
        self._save_and_navigate({'ok': True, 'start_pose': True})
        self.assertIsNone(self.sent)

    # load
    def test_load_switches_config_and_restarts_only_nav(self):
        self._status()
        self._standing()
        resp = self._post('map_load', map_name='hall')
        self.assertContains(resp, 'navigation is restarting')
        ros = self._config()['ros']
        self.assertEqual(ros['nav_launch'], 'cmexamini_nav_localization.launch.py')
        self.assertEqual(ros['nav_map'], 'hall')
        self.assertEqual(ros['domain_id'], 13)
        compose = [c for c in self.calls if 'compose' in c]
        self.assertEqual(len(compose), 1)
        self.assertEqual(compose[0][-6:],
                         ['nav', 'up', '-d', '--no-deps', '--force-recreate', 'nav'])
        # The status of the old container must not be taken for the new one's.
        self.assertIsNone(self.mc.get_map_status())

    def test_load_accepts_unquoted_env_of_older_cmexa_install(self):
        self.env_quote = ''
        self._status()
        self._standing()
        resp = self._post('map_load', map_name='hall')
        self.assertContains(resp, 'navigation is restarting')
        self.assertEqual(self._config()['ros']['nav_map'], 'hall')

    def test_new_map_switches_to_mapping(self):
        self._status(mode='localization', map_name='hall', map_id='hall')
        self._standing()
        self._post('map_new')
        self.assertEqual(self._config()['ros']['nav_launch'],
                         'cmexamini_nav_mapping.launch.py')

    def _assert_not_switched(self):
        self.assertEqual(self._config()['ros'],
                         {'domain_id': 13, 'nav_launch': 'cmexamini_nav_mapping.launch.py'})

    def test_load_unknown_map_refused(self):
        self._status()
        self._standing()
        for name in ('', 'other', '../hall'):
            self._post('map_load', map_name=name)
        self.assertEqual(self.calls, [])
        self._assert_not_switched()

    def test_switch_refused_unless_standing_still(self):
        self._status()
        self._post('map_load', map_name='hall')     # no odometry at all
        self._standing()
        self.mc.current_velocity['z'] = 0.3
        self._post('map_load', map_name='hall')
        self._post('map_new')
        self.mc.current_velocity['z'] = 0.0
        self.mc.current_nav_status = 'navigating'
        self._post('map_load', map_name='hall')
        self.assertEqual(self.calls, [])
        self._assert_not_switched()

    def test_failed_restart_restores_config(self):
        self._status()
        self._standing()
        self.compose_rc = 1
        resp = self._post('map_load', map_name='hall')
        self.assertContains(resp, 'boom')
        self._assert_not_switched()

    def test_old_cmexa_install_does_not_load_the_wrong_map(self):
        self._status()
        self._standing()
        self.env_map = 'something_else'
        self._post('map_load', map_name='hall')
        self.assertFalse([c for c in self.calls if 'compose' in c])
        self._assert_not_switched()

    def test_missing_robot_yaml_is_not_replaced(self):
        self._status()
        self._standing()
        self.os.unlink(self.yaml)
        self._post('map_load', map_name='hall')
        self.assertFalse(self.os.path.exists(self.yaml))

    # poses
    def _navigate(self, map_id):
        from .models import RobotPose
        pose = RobotPose.objects.create(name='P', position_x=1, position_y=1,
                                        orientation_z=0, map_id=map_id)
        with mock.patch('amr_control.views.send_move_base_goal', return_value=True) as goal:
            self._post('handle_button', button_type='navigate_to_pose', pose_id=pose.id)
        return goal.called

    def test_pose_only_usable_on_its_map(self):
        self._status(mode='localization', map_name='hall', map_id='hall')
        self.assertTrue(self._navigate('hall'))
        self.assertTrue(self._navigate('mapping-0'))     # recorded while mapping hall
        for other in ('mapping-1', 'default', '', 'hall_2'):
            self.assertFalse(self._navigate(other), other)

    def test_pose_of_earlier_mapping_session_refused(self):
        self._status()
        self.assertTrue(self._navigate('mapping-1'))
        self.assertFalse(self._navigate('mapping-0'))
        self.assertFalse(self._navigate('hall'))

    def test_poses_blocked_while_nav_restarts(self):
        from .models import RobotPose
        self._status(mode='localization', map_name='hall', map_id='hall')
        self._age_status()
        self.assertFalse(self._navigate('hall'))
        before = RobotPose.objects.count()
        self._post('handle_button', button_type='save_pose', pose_name='Q')
        self.assertEqual(RobotPose.objects.count(), before)

    def test_missing_map_file_blocks_poses(self):
        self._status(mode='localization', map_name='hall', map_id=None)
        self.assertFalse(self._navigate('hall'))

    def test_robot_without_map_manager_works_as_before(self):
        self.assertTrue(self._navigate('default'))
        self.assertTrue(self._navigate(''))
        self.assertFalse(self._navigate('hall'))
