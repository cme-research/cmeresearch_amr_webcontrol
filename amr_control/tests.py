from django.test import TestCase, Client
from django.urls import reverse
from unittest import mock


class ViewTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='viewer', password='pw12345')
        self.client.force_login(self.user)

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
