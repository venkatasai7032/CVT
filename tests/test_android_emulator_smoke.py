#!/usr/bin/env python3
"""Synthetic PNG and fake-ADB tests; these do not run an emulator."""
from contextlib import redirect_stdout
import importlib.util
import io
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zlib

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'test-android-emulator.py'
spec = importlib.util.spec_from_file_location('vp_emulator_smoke', SCRIPT)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def chunk(name, data):
    return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data) & 0xffffffff)


def png(mode=0, bpp=4, dark=False):
    width, height = 400, 300
    rows, prev = [], bytearray(width * bpp)
    for y in range(height):
        row = bytearray()
        for x in range(width):
            v = (x + 3*y) % 256
            if dark:
                v //= 4
            row.extend((v, (v * 2) % 256, (v * 3) % 256))
            if bpp == 4:
                row.append(255)
        data = bytearray()
        for i, value in enumerate(row):
            left = row[i-bpp] if i >= bpp else 0
            up = prev[i]
            corner = prev[i-bpp] if i >= bpp else 0
            if mode == 0: predictor = 0
            elif mode == 1: predictor = left
            elif mode == 2: predictor = up
            elif mode == 3: predictor = (left+up)//2
            else:
                p = left+up-corner
                a,b,c = abs(p-left),abs(p-up),abs(p-corner)
                predictor = left if a <= b and a <= c else up if b <= c else corner
            data.append((value-predictor) & 255)
        rows.append(bytes([mode])+data)
        prev = row
    header = struct.pack('>IIBBBBB', width, height, 8, 6 if bpp == 4 else 2, 0, 0, 0)
    return smoke.PNG_MAGIC + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b'')


class ScreenshotTests(unittest.TestCase):
    def test_all_filters_and_rgb_rgba(self):
        reference = smoke.summarize_png(png())
        self.assertGreaterEqual(reference['colors'], 8)
        for bpp in (3, 4):
            for mode in range(5):
                report = smoke.summarize_png(png(mode, bpp))
                self.assertEqual(report, reference)

    def test_rejects_invalid_and_truncated_png(self):
        valid = png()
        for bad in (b'', valid[:-5], valid[:25] + b'X' + valid[26:]):
            with self.assertRaises(ValueError):
                smoke.summarize_png(bad)

    def test_optional_thumbnail_is_bounded_png(self):
        image = smoke.summarize_png(png(), thumbnail=True)['thumbnail']
        self.assertTrue(image.startswith(smoke.PNG_MAGIC))
        self.assertEqual(struct.unpack_from('>II', image, 16), (160, 90))
        self.assertLess(len(image), 21000)

    def test_brightness_difference(self):
        self.assertLess(smoke.summarize_png(png(dark=True))['mean'], smoke.summarize_png(png())['mean'] * 0.7)


class PauseImageChecks(unittest.TestCase):
    def test_pause_and_resume_require_matching_size_and_brightness(self):
        game = {'width': 1280, 'height': 720, 'mean': 0.6}
        paused = {'width': 1280, 'height': 720, 'mean': 0.2}
        smoke.require_paused_view(game, paused)
        smoke.require_resumed_view(game, dict(game))
        with self.assertRaisesRegex(RuntimeError, 'pause'):
            smoke.require_paused_view(game, dict(game))
        with self.assertRaisesRegex(RuntimeError, 'resume'):
            smoke.require_resumed_view(game, paused)
        with self.assertRaisesRegex(RuntimeError, 'pause'):
            smoke.require_paused_view(game, {'width': 720, 'height': 1280, 'mean': 0.2})


class GodotLogTests(unittest.TestCase):
    def test_detects_runtime_errors_but_not_warnings(self):
        log = ('I/godot: ready\nE/godot: WARNING: shader cache cold\n'
               'E/godot: ERROR: shader failed\nE/godot: SCRIPT ERROR: bad call\n'
               'E/godot: Parse Error: bad syntax\n')
        errors = smoke.godot_error_lines(log)
        self.assertEqual(len(errors), 3)
        self.assertNotIn('WARNING', '\n'.join(errors))


class EmulatorWaitTests(unittest.TestCase):
    def test_ignores_splash_until_post_draw_marker(self):
        class Fake:
            def __init__(self):
                self.logs = iter(['Godot splash', 'VP_ANDROID_RENDER_READY'])
                self.running_checks = 0
                self.screenshots = 0
            def run(self, *args, **kwargs): return next(self.logs)
            def screenshot(self, _path):
                self.screenshots += 1
                return {'width': 1920, 'height': 1080, 'colors': 20}
            def require_running(self): self.running_checks += 1
        fake = Fake()
        with patch.object(smoke.time, 'sleep') as sleep:
            report = smoke.wait_for_game_screen(fake, Path('unused'), timeout=30)
        self.assertEqual(report['colors'], 20)
        self.assertEqual(fake.screenshots, 1)
        self.assertEqual(fake.running_checks, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [8, 3])

    def test_stops_after_deadline_without_marker(self):
        class Fake:
            def run(self, *args, **kwargs): return 'Godot splash'
            def screenshot(self, _path): return {'width': 1920, 'height': 1080, 'colors': 32}
            def require_running(self): pass
        with patch.object(smoke.time, 'monotonic', side_effect=[10, 11]):
            with self.assertRaisesRegex(RuntimeError, 'post-draw readiness marker'):
                smoke.wait_for_game_screen(Fake(), Path('unused'), timeout=0.5)


class TouchMarkerTests(unittest.TestCase):
    def test_waits_for_marker_and_checks_liveness(self):
        class Fake:
            def __init__(self):
                self.logs = iter(['ready only', 'VP_ANDROID_TOUCH_MOVED'])
                self.checks = 0
            def require_running(self): self.checks += 1
            def run(self, *args, **kwargs): return next(self.logs)
        fake = Fake()
        with patch.object(smoke.time, 'sleep') as sleep:
            smoke.wait_for_marker(fake, 'VP_ANDROID_TOUCH_MOVED')
        self.assertEqual(fake.checks, 2)
        sleep.assert_called_once_with(2)

    def test_background_marker_does_not_require_game_focus(self):
        class Fake:
            def require_running(self): raise AssertionError('focus must not be required')
            def run(self, *args, **kwargs): return 'VP_ANDROID_MOTION_STOPPED'
        smoke.wait_for_marker(Fake(), 'VP_ANDROID_MOTION_STOPPED', require_focus=False)

    def test_missing_marker_fails(self):
        class Fake:
            def require_running(self): pass
            def run(self, *args, **kwargs): return 'no touch'
        with patch.object(smoke.time, 'monotonic', side_effect=[10, 11]):
            with self.assertRaisesRegex(RuntimeError, 'marker VP_ANDROID_TOUCH_LOOKED'):
                smoke.wait_for_marker(Fake(), 'VP_ANDROID_TOUCH_LOOKED', timeout=0.5)


class SettingsRestartTests(unittest.TestCase):
    class Fake:
        def __init__(self, *, settings='[controls]\nlook_level=4\ninvert_vertical=true\n', fail_guard=0, pid_after='102'):
            self.settings, self.fail_guard, self.pid_after = settings, fail_guard, pid_after
            self.calls, self.guards, self.pid_reads = [], 0, 0
        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard: raise RuntimeError('not emulator')
        def require_running(self): self.calls.append(('focused',))
        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[0] == 'logcat': return 'VP_ANDROID_RENDER_READY'
            if args[:3] == ('shell', 'run-as', smoke.PACKAGE): return self.settings
            if args == ('shell', 'pidof', smoke.PACKAGE):
                self.pid_reads += 1
                return '101' if self.pid_reads == 1 else self.pid_after
            if args[:3] == ('shell', 'am', 'start'): return 'Status: ok'
            return ''
        def screenshot(self, path):
            self.calls.append(('screenshot',))
            return {'width': 1280, 'height': 720, 'colors': 20}

    def test_settings_parser_rejects_invalid_or_nonmatching_contents(self):
        good = '[controls]\nlook_level=4\ninvert_vertical=true\n'
        self.assertTrue(smoke.is_expected_smoke_settings(good))
        for value in ('', good.replace('4', '3'), good.replace('true', 'false'),
                      good + 'invert_vertical=false\n', 'x' * 4097):
            self.assertFalse(smoke.is_expected_smoke_settings(value))

    def test_restart_requires_fresh_render_and_new_process(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'), patch.object(smoke, 'wait_for_marker') as loaded, \
                patch.object(smoke, 'wait_for_fresh_render') as rendered, redirect_stdout(io.StringIO()):
            smoke.exercise_emulator_settings_restart(fake, Path('/tmp/unused'))
        loaded.assert_called_once_with(fake, 'VP_ANDROID_SETTINGS_RELOADED', timeout=90)
        rendered.assert_called_once_with(fake, 1)
        self.assertIn(('shell', 'am', 'force-stop', smoke.PACKAGE), fake.calls)
        self.assertEqual(fake.guards, 3)
        fake = self.Fake(pid_after='101')
        with patch.object(smoke.time, 'sleep'), patch.object(smoke, 'wait_for_marker'), \
                patch.object(smoke, 'wait_for_fresh_render'):
            with self.assertRaisesRegex(RuntimeError, 'new game process'):
                smoke.exercise_emulator_settings_restart(fake, Path('/tmp/unused'))

    def test_guard_or_bad_settings_cannot_force_stop(self):
        for fake in (self.Fake(fail_guard=1), self.Fake(fail_guard=2), self.Fake(settings='private bad data')):
            with patch.object(smoke.time, 'sleep'):
                with self.assertRaises(RuntimeError):
                    smoke.exercise_emulator_settings_restart(fake, Path('/tmp/unused'))
            self.assertNotIn(('shell', 'am', 'force-stop', smoke.PACKAGE), fake.calls)

    def test_wait_for_new_render_marker(self):
        class Fake:
            def __init__(self): self.logs = iter(['VP_ANDROID_RENDER_READY', 'VP_ANDROID_RENDER_READY VP_ANDROID_RENDER_READY'])
            def require_running(self): pass
            def run(self, *args, **kwargs): return next(self.logs)
        with patch.object(smoke.time, 'sleep') as sleep:
            smoke.wait_for_fresh_render(Fake(), 1)
        sleep.assert_called_once_with(2)


class EmulatorRotationTests(unittest.TestCase):
    class Fake:
        def __init__(self, *, fail_guard=0, bad_screenshot=False, ignore_restore=False):
            self.calls, self.guards, self.fail_guard = [], 0, fail_guard
            self.accel, self.user = '1', '0'
            self.bad_screenshot, self.ignore_restore = bad_screenshot, ignore_restore
            self.paused = False
            self.backgrounded = False
            self.pid = '101'
        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard: raise RuntimeError('not emulator')
        def require_running(self): self.calls.append(('focused',))
        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[:3] == ('shell', 'settings', 'get'):
                return self.accel if args[-1] == 'accelerometer_rotation' else self.user
            if args[:3] == ('shell', 'settings', 'put'):
                key, value = args[-2:]
                if self.ignore_restore and key == 'user_rotation' and value == '0' and self.accel == '0':
                    return ''
                if key == 'accelerometer_rotation': self.accel = value
                else: self.user = value
                return ''
            if args[:3] == ('shell', 'input', 'touchscreen'):
                self.paused = True
            elif args[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_HOME'):
                self.backgrounded, self.paused = True, True
            elif args[:3] == ('shell', 'input', 'keyevent'):
                self.paused = False
            elif args[:3] == ('shell', 'am', 'start'):
                self.backgrounded = False
                return 'Status: ok'
            elif args == ('shell', 'pidof', smoke.PACKAGE):
                return self.pid
            return ''
        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720,
                    'colors': 20 if not self.bad_screenshot else 1,
                    'mean': 0.2 if self.paused else 0.5}

    def test_rotation_requests_switch_both_directions_and_restore_settings(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()):
            smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        puts = [call[-2:] for call in fake.calls if call[:3] == ('shell', 'settings', 'put')]
        self.assertEqual(puts, [
            ('accelerometer_rotation', '0'), ('user_rotation', '1'),
            ('user_rotation', '3'), ('accelerometer_rotation', '0'),
            ('user_rotation', '0'), ('accelerometer_rotation', '1')])
        self.assertEqual(fake.accel, '1')
        self.assertEqual(fake.user, '0')
        self.assertEqual(fake.guards, 6)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        self.assertTrue(any('rotation-90.png' in path for path in screenshots))
        self.assertTrue(any('rotation-270.png' in path for path in screenshots))
        self.assertTrue(any('landscape-restored.png' in path for path in screenshots))

    def test_rotation_also_checks_paused_orientations(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()):
            smoke.exercise_emulator_landscape_rotation(
                fake, Path('/tmp/unused'), touch_check=True)
        taps = [call for call in fake.calls
                if call[:3] == ('shell', 'input', 'touchscreen')]
        backs = [call for call in fake.calls
                 if call[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_BACK')]
        self.assertEqual(len(taps), 3)
        self.assertEqual(len(backs), 5)
        homes = [call for call in fake.calls
                 if call[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_HOME')]
        self.assertEqual(len(homes), 4)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        for name in ('rotation-90-background-paused.png',
                     'rotation-90-foreground-resumed.png',
                     'rotation-270-background-paused.png',
                     'rotation-270-foreground-resumed.png',
                     'rotation-paused-90-background.png',
                     'rotation-paused-270-background.png',
                     'landscape-rotation-paused-90.png',
                     'landscape-rotation-paused-270.png',
                     'landscape-restored-resumed.png'):
            self.assertTrue(any(name in path for path in screenshots), name)
        self.assertFalse(fake.paused)
        self.assertEqual((fake.accel, fake.user), ('1', '0'))

    def test_refuses_unknown_settings_and_guard_failures(self):
        for accel, user in [('2', '0'), ('1', '9')]:
            fake = self.Fake()
            fake.accel, fake.user = accel, user
            with self.assertRaises(RuntimeError):
                smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
            self.assertFalse(any(call[:3] == ('shell', 'settings', 'put') for call in fake.calls))
        fake = self.Fake(fail_guard=1)
        with self.assertRaisesRegex(RuntimeError, 'not emulator'):
            smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        self.assertFalse(any(call[:3] == ('shell', 'settings', 'put') for call in fake.calls))
        fake = self.Fake(fail_guard=2)
        with self.assertRaisesRegex(RuntimeError, 'not emulator'):
            smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        self.assertFalse(any(call[:3] == ('shell', 'settings', 'put') for call in fake.calls))

    def test_failure_after_rotation_still_restores_emulator_settings(self):
        fake = self.Fake(bad_screenshot=True)
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'requested rotation 90'):
                smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        self.assertEqual(fake.accel, '1')
        self.assertEqual(fake.user, '0')
        self.assertEqual(sum(call[:3] == ('shell', 'settings', 'put') for call in fake.calls), 5)
        fake = self.Fake(ignore_restore=True)
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'were not restored'):
                smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        self.assertEqual(fake.accel, '1')
        self.assertEqual(fake.user, '3')


class EmulatorInstallSettlingTests(unittest.TestCase):
    def test_bounded_cli_value(self):
        self.assertEqual(smoke.settle_seconds('0'), 0)
        self.assertEqual(smoke.settle_seconds('30'), 30)
        for value in ('-1', '31', '1.5', 'secret'):
            with self.assertRaises(smoke.argparse.ArgumentTypeError):
                smoke.settle_seconds(value)

    def test_wait_requires_guard_and_never_waits_on_guard_failure(self):
        class Fake:
            def __init__(self, ok): self.ok, self.calls = ok, 0
            def require_emulator(self):
                self.calls += 1
                if not self.ok: raise RuntimeError('not emulator')
        fake = Fake(True)
        with patch.object(smoke.time, 'sleep') as sleeper, redirect_stdout(io.StringIO()):
            smoke.wait_after_emulator_install(fake, 15)
        self.assertEqual(fake.calls, 1)
        sleeper.assert_called_once_with(15)
        fake = Fake(False)
        with patch.object(smoke.time, 'sleep') as sleeper, self.assertRaises(RuntimeError):
            smoke.wait_after_emulator_install(fake, 15)
        sleeper.assert_not_called()
        with patch.object(smoke.time, 'sleep') as sleeper:
            smoke.wait_after_emulator_install(fake, 0)
            with self.assertRaises(ValueError): smoke.wait_after_emulator_install(fake, 31)
        sleeper.assert_not_called()


class StartupDiagnosticsTests(unittest.TestCase):
    def test_allowlisted_events_only_no_private_content(self):
        logs = """V/Godot   (  123): OnCreate: private-host
D/GodotActivity(  123): Starting intent PRIVATE with params TOKEN
V/Godot   (  123): Godot native layer initialization completed: true
V/Godot   (  123): Godot native layer setup completed
D/GodotRenderer(  456): Destroying Godot Engine
V/Godot   (  123): OnDestroy: private-host
E/GodotFragment(  123): Engine initialization failed private-reason
I/Other(123): OnCreate: private-host
V/Godot(123): This private log must never appear
"""
        result = smoke.startup_lifecycle_events(logs)
        self.assertEqual(result, ['create', 'activity_create', 'native_init_true', 'native_setup',
                                  'render_thread_destroy', 'destroy', 'fragment_init_failed'])
        self.assertNotIn('PRIVATE', repr(result))
        self.assertNotIn('private', repr(result))
        self.assertEqual(len(smoke.startup_lifecycle_events(logs * 100)), 35)

    def test_window_events_only_expose_fixed_labels_for_exact_package(self):
        log = """I/wm_create_activity(  88): [0,123,2,org.vicepatrol.mobile/com.godot.game.GodotApp,secret-intent]
I/wm_relaunch_activity(  88): [0,123,2,org.vicepatrol.mobile/com.godot.game.GodotApp,40000200]
I/wm_destroy_activity(  88): [0,123,2,org.vicepatrol.mobile/com.godot.game.GodotApp,config-change-private]
I/wm_destroy_activity(  88): [0,123,2,notorg.vicepatrol.mobile/Other,finish]
I/wm_create_activity(  88): [0,123,2,org.vicepatrol.mobile.other/Other,private]
I/other(88): org.vicepatrol.mobile/com.godot.game.GodotApp secret
"""
        self.assertEqual(smoke.startup_window_events(log), ['wm_create_activity', 'wm_relaunch_activity:mask=0x40000200',
                                                            'wm_destroy_activity:config_or_relaunch'])
        self.assertEqual(len(smoke.startup_window_events(log * 50)), 35)
        self.assertNotIn('private', repr(smoke.startup_window_events(log)))

    def test_window_report_refuses_nonemulator(self):
        class Fake:
            def __init__(self): self.calls = []
            def require_emulator(self): raise RuntimeError('not emulator')
            def run(self, *args, **kwargs): self.calls.append(args)
        fake = Fake()
        with redirect_stdout(io.StringIO()): smoke.report_startup_window_events(fake)
        self.assertEqual(fake.calls, [])

    def test_verbose_settings_refuse_nonemulator(self):
        class Fake:
            def __init__(self): self.calls = []
            def require_emulator(self): self.calls.append('guard'); raise RuntimeError('not emulator')
            def run(self, *args, **kwargs): self.calls.append(args)
        fake = Fake()
        with redirect_stdout(io.StringIO()): smoke.enable_startup_diagnostics(fake)
        self.assertEqual(fake.calls, ['guard'])

    def test_verbose_settings_after_emulator_guard(self):
        class Fake:
            def __init__(self): self.calls = []
            def require_emulator(self): self.calls.append(('guard',))
            def run(self, *args, **kwargs): self.calls.append(args)
        fake = Fake()
        smoke.enable_startup_diagnostics(fake)
        self.assertEqual(fake.calls, [('guard',), ('shell', 'setprop', 'log.tag.Godot', 'VERBOSE'),
                                      ('shell', 'setprop', 'log.tag.GodotActivity', 'VERBOSE')])

    def test_lifecycle_report_refuses_nonemulator(self):
        class Fake:
            def __init__(self): self.calls = []
            def require_emulator(self): raise RuntimeError('not emulator')
            def run(self, *args, **kwargs): self.calls.append(args)
        fake = Fake()
        with redirect_stdout(io.StringIO()): smoke.report_startup_lifecycle(fake)
        self.assertEqual(fake.calls, [])

    def test_lifecycle_report_never_prints_raw_logs(self):
        class Fake:
            def require_emulator(self): pass
            def run(self, *args, **kwargs): return 'V/Godot( 1): OnCreate: sensitive-token'
        output = io.StringIO()
        with redirect_stdout(output): smoke.report_startup_lifecycle(Fake())
        self.assertIn('create', output.getvalue())
        self.assertNotIn('sensitive-token', output.getvalue())


class MultitouchCapabilityTests(unittest.TestCase):
    def test_requires_slots_tracking_and_xy_ranges(self):
        text = """add device 1: /dev/input/event3
  name: "generic touch"
  events:
    ABS (0003): ABS_MT_SLOT : value 0, min 0, max 9, fuzz 0
                ABS_MT_POSITION_X : value 0, min 0, max 32767, fuzz 0
                ABS_MT_POSITION_Y : value 0, min 0, max 32767, fuzz 0
                ABS_MT_TRACKING_ID : value 0, min 0, max 65535
add device 2: /dev/input/event4
    ABS_MT_POSITION_X : value 0, min 0, max 1000
"""
        devices = smoke.find_multitouch_devices(text)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]['path'], '/dev/input/event3')
        self.assertEqual(devices[0]['name'], 'generic touch')
        self.assertEqual(devices[0]['ranges']['ABS_MT_POSITION_X'], [0, 32767])
        unsafe_name = text.replace('generic touch', '::error::bad%' + 'X' * 100)
        safe_name = smoke.find_multitouch_devices(unsafe_name)[0]['name']
        self.assertEqual(len(safe_name), 64)
        self.assertNotIn(':', safe_name)
        self.assertNotIn('%', safe_name)
        self.assertEqual(smoke.find_multitouch_devices(text.replace('  name: "generic touch"', ''))[0]['name'], 'unknown')
        self.assertEqual(smoke.find_multitouch_devices(text.replace('ABS_MT_TRACKING_ID', 'missing')), [])
        self.assertEqual(smoke.find_multitouch_devices(text.replace('/dev/input/event3', '/dev/input/evil;')), [])


    def test_viewport_parser_only_reports_known_mapper_metadata(self):
        devices = [{'name': 'virtio_input_multi_touch_1'}, {'name': 'virtio_input_multi_touch_2'}]
        dump = """Event Hub State:
  Device 7: virtio_input_multi_touch_1
    Viewport INTERNAL: displayId=88, orientation=3, isActive=[1]
Input Reader State (Nums of device: 3):
  Device 8: virtio_input_multi_touch_1
    Touch Input Mapper (mode - DIRECT):
      Viewport INTERNAL: displayId=0, uniqueId=private, port=0, orientation=1, logicalFrame=[0, 0, 1280, 720], isActive=[1]
      RawToDisplay Transform: (ROT_0) (SCALE)
          0.0391  0.0000  0.0000
          0.0000  0.0220  0.0000
          0.0000  0.0000  1.0000
  Device 9: virtio_input_multi_touch_2
    Touch Input Mapper (mode - DISABLED):
      Viewport INTERNAL: displayId=-1, uniqueId=, port=<none>, orientation=0, isActive=[0]
  Device 10: private device
    Touch Input Mapper (mode - DIRECT):
      Viewport INTERNAL: displayId=123, orientation=0, isActive=[1]
"""
        observations = smoke.find_touch_viewports(dump, devices)
        self.assertEqual(observations, [
            {'name': 'virtio_input_multi_touch_1', 'display_id': 0, 'orientation': 1, 'active': True,
             'rounded_transform': [[0.0391, 0.0, 0.0], [0.0, 0.022, 0.0], [0.0, 0.0, 1.0]]},
            {'name': 'virtio_input_multi_touch_2', 'display_id': -1, 'orientation': 0, 'active': False},
        ])
        self.assertNotIn('private', repr(observations))
        self.assertEqual(smoke.find_touch_viewports(dump.replace('Input Reader State', 'different format'), devices), [])
        self.assertEqual(smoke.find_touch_viewports(dump, []), [])
        self.assertEqual(smoke.find_touch_viewports(dump.replace('Touch Input Mapper', 'unknown mapper'), devices), [])
        after_reader = '''Input Reader State:
  Device 2: virtio_input_multi_touch_1
  NextTimeout: 0
  Touch Input Mapper (mode - DIRECT):
    Viewport INTERNAL: displayId=0, orientation=0, isActive=[1]
'''
        self.assertEqual(smoke.find_touch_viewports(after_reader, devices), [])

    def test_probe_checks_emulator_before_and_after_root(self):
        class Fake:
            def __init__(self): self.calls = []
            def require_emulator(self): self.calls.append(('guard',))
            def run(self, *args, **kwargs):
                self.calls.append(args)
                return {'root': 'restarting adbd as root', 'wait-for-device': '',
                        'id': '0', 'getevent': ''}.get(args[0] if args[0] != 'shell' else args[1], '')
        fake = Fake()
        output = io.StringIO()
        with redirect_stdout(output):
            smoke.probe_emulator_multitouch(fake)
        self.assertIn('candidates (0,', output.getvalue())
        self.assertEqual(fake.calls, [('guard',), ('root',), ('wait-for-device',), ('guard',),
                                      ('shell', 'id', '-u'), ('shell', 'getevent', '-lp'),
                                      ('shell', 'dumpsys', 'input')])

    def test_probe_bounds_ci_annotations_and_never_prints_raw_dump(self):
        devices = [{'path': f'/dev/input/event{i}', 'name': f'touch_{i}',
                    'ranges': {'ABS_MT_SLOT': [0, 10], 'ABS_MT_POSITION_X': [0, 32767],
                               'ABS_MT_POSITION_Y': [0, 32767]}} for i in range(20)]
        mappings = [{'name': f'touch_{i}', 'display_id': i, 'orientation': 0, 'active': True}
                    for i in range(20)]
        class Fake:
            def require_emulator(self): pass
            def run(self, *args, **kwargs):
                return '0' if args == ('shell', 'id', '-u') else 'private dump content'
        output = io.StringIO()
        with redirect_stdout(output), patch.object(smoke, 'find_multitouch_devices', return_value=devices), \
                patch.object(smoke, 'find_touch_viewports', return_value=mappings):
            smoke.probe_emulator_multitouch(Fake())
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn('candidates (20,', lines[0])
        self.assertIn('observations (20,', lines[1])
        self.assertIn('touch_15', lines[0])
        self.assertNotIn('touch_16', output.getvalue())
        self.assertNotIn('private dump content', output.getvalue())

    def test_probe_stops_on_guard_failure_or_unavailable_root(self):
        class Fake:
            def __init__(self, fail_guard=0, uid='0'):
                self.calls, self.guards, self.fail_guard, self.uid = [], 0, fail_guard, uid
            def require_emulator(self):
                self.guards += 1
                self.calls.append(('guard',))
                if self.guards == self.fail_guard: raise RuntimeError('not emulator')
            def run(self, *args, **kwargs):
                self.calls.append(args)
                return self.uid if args == ('shell', 'id', '-u') else ''
        for failing_guard, expected in [(1, [('guard',)]), (2, [('guard',), ('root',), ('wait-for-device',), ('guard',)])]:
            fake = Fake(fail_guard=failing_guard)
            output = io.StringIO()
            with redirect_stdout(output):
                smoke.probe_emulator_multitouch(fake)
            self.assertIn('probe was unavailable', output.getvalue())
            self.assertEqual(fake.calls, expected)
        fake = Fake(uid='2000')
        output = io.StringIO()
        with redirect_stdout(output):
            smoke.probe_emulator_multitouch(fake)
        self.assertIn('adb root unavailable', output.getvalue())
        self.assertNotIn(('shell', 'getevent', '-lp'), fake.calls)


class FrameworkMultitouchTests(unittest.TestCase):
    class Fake:
        def __init__(self, fail_guard=0, result='VP_MULTI_TOUCH_INJECTION_COMPLETE', old_marker=False):
            self.calls, self.guards, self.fail_guard, self.result, self.old_marker = [], 0, fail_guard, result, old_marker
        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard: raise RuntimeError('not emulator')
        def require_running(self): self.calls.append(('focused',))
        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[0] == 'logcat':
                return 'VP_ANDROID_MULTI_TOUCH_LOOK_MOVE_RUN' if self.old_marker else ''
            if args[:2] == ('shell', 'env'): return self.result
            return ''

    def test_guarded_injection_requires_fresh_game_marker_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as temp:
            dex = Path(temp) / 'fixture.dex'
            dex.write_bytes(b'fixture')
            fake = self.Fake()
            with redirect_stdout(io.StringIO()), patch.object(smoke, 'wait_for_marker') as marker:
                smoke.exercise_emulator_multitouch(fake, dex)
            self.assertEqual([call.args[1] for call in marker.call_args_list], [
                'VP_ANDROID_MULTI_TOUCH_LOOK_MOVE_RUN', 'VP_ANDROID_MULTI_TOUCH_AFTER_RUN_RELEASE',
                'VP_ANDROID_MULTI_TOUCH_AFTER_LOOK_RELEASE', 'VP_ANDROID_MULTI_TOUCH_ALL_RELEASED',
                'VP_ANDROID_PAUSE_HELD_CONTROLS_CLEARED', 'VP_ANDROID_PAUSE_STALE_DRAGS_IGNORED'])
            self.assertEqual(fake.calls[0:2], [('guard',), ('focused',)])
            self.assertIn(('shell', 'rm', '-f', '/data/local/tmp/vice-patrol-ci-multitouch.dex'), fake.calls)
            self.assertEqual(sum(call == ('guard',) for call in fake.calls), 3)
            self.assertTrue(any(call[:2] == ('shell', 'env') for call in fake.calls))

    def test_refuses_nonemulator_and_stale_marker_before_push(self):
        with tempfile.TemporaryDirectory() as temp:
            dex = Path(temp) / 'fixture.dex'
            dex.write_bytes(b'fixture')
            for fake in (self.Fake(fail_guard=1), self.Fake(old_marker=True)):
                with self.assertRaises(RuntimeError): smoke.exercise_emulator_multitouch(fake, dex)
                self.assertFalse(any(call[0] == 'push' for call in fake.calls))

    def test_second_guard_failure_prevents_injection_and_still_checks_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            dex = Path(temp) / 'fixture.dex'
            dex.write_bytes(b'fixture')
            fake = self.Fake(fail_guard=2)
            with self.assertRaisesRegex(RuntimeError, 'not emulator'):
                smoke.exercise_emulator_multitouch(fake, dex)
            self.assertFalse(any(call[:2] == ('shell', 'env') for call in fake.calls))
            self.assertIn(('shell', 'rm', '-f', '/data/local/tmp/vice-patrol-ci-multitouch.dex'), fake.calls)

    def test_missing_game_marker_or_exact_completion_fails_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as temp:
            dex = Path(temp) / 'fixture.dex'
            dex.write_bytes(b'fixture')
            fake = self.Fake()
            with patch.object(smoke, 'wait_for_marker', side_effect=[None, RuntimeError('marker missing')]):
                with self.assertRaisesRegex(RuntimeError, 'marker missing'):
                    smoke.exercise_emulator_multitouch(fake, dex)
            self.assertIn(('shell', 'rm', '-f', '/data/local/tmp/vice-patrol-ci-multitouch.dex'), fake.calls)
            fake = self.Fake(result='NOT_VP_MULTI_TOUCH_INJECTION_COMPLETE')
            with self.assertRaisesRegex(RuntimeError, 'injector did not complete'):
                smoke.exercise_emulator_multitouch(fake, dex)
            self.assertIn(('shell', 'rm', '-f', '/data/local/tmp/vice-patrol-ci-multitouch.dex'), fake.calls)

    def test_missing_dex_never_contacts_device(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = self.Fake()
            with self.assertRaisesRegex(RuntimeError, 'DEX missing'):
                smoke.exercise_emulator_multitouch(fake, Path(temp) / 'missing.dex')
            self.assertEqual(fake.calls, [])

    def test_bad_injector_output_does_not_count_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            dex = Path(temp) / 'fixture.dex'
            dex.write_bytes(b'fixture')
            fake = self.Fake(result='private VP_MULTI_TOUCH_FAILURE_SecurityException data')
            with self.assertRaisesRegex(RuntimeError, 'VP_MULTI_TOUCH_FAILURE_SecurityException'):
                smoke.exercise_emulator_multitouch(fake, dex)
            self.assertIn(('shell', 'rm', '-f', '/data/local/tmp/vice-patrol-ci-multitouch.dex'), fake.calls)


class EmulatorGuardTests(unittest.TestCase):
    def test_fixed_emulator_target_for_all_commands(self):
        with patch.object(smoke.subprocess, 'run') as runner:
            runner.return_value.returncode = 0
            runner.return_value.stdout = b'1\n'
            smoke.Emulator('fake-adb').require_emulator()
            self.assertEqual(runner.call_args.args[0][:3], ['fake-adb', '-s', 'emulator-5554'])

    def test_refuses_non_emulator_before_install(self):
        with tempfile.TemporaryDirectory() as temp:
            apk = Path(temp) / 'game.apk'
            apk.write_bytes(b'fake')
            with patch.object(smoke.subprocess, 'run') as runner:
                runner.return_value.returncode = 0
                runner.return_value.stdout = b'0\n'
                with self.assertRaisesRegex(RuntimeError, 'not the expected'):
                    smoke.run_smoke('fake-adb', apk, Path(temp) / 'out')
                self.assertEqual(runner.call_count, 1)
                self.assertNotIn('install', runner.call_args.args[0])


class EmulatorCutoutTests(unittest.TestCase):
    corner = smoke.CUTOUT_OVERLAY_PREFIX + 'corner'
    tall = smoke.CUTOUT_OVERLAY_PREFIX + 'tall'

    class Fake:
        def __init__(self, *, overlays=None, list_fails=False, enable_fails=False,
                     disable_ignored=False, fail_guard=0, changes_safe_area=True):
            self.overlays = dict(overlays if overlays is not None else {
                EmulatorCutoutTests.corner: False,
                EmulatorCutoutTests.tall: False,
            })
            self.list_fails, self.enable_fails = list_fails, enable_fails
            self.disable_ignored, self.fail_guard = disable_ignored, fail_guard
            self.changes_safe_area = changes_safe_area
            self.calls, self.guards = [], 0
            self.accel, self.user = '1', '0'
            self.safe_area = (0, 0, 1280, 720)
            self.safe_area_log = []

        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard:
                raise RuntimeError('not emulator')

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[:3] == ('shell', 'settings', 'get'):
                return self.accel if args[-1] == 'accelerometer_rotation' else self.user
            if args[:3] == ('shell', 'settings', 'put'):
                key, value = args[-2:]
                if key == 'accelerometer_rotation':
                    self.accel = value
                else:
                    self.user = value
                return ''
            if args[0] == 'logcat':
                self.safe_area_log.append(self.safe_area)
                return '\n'.join(
                    'I/godot: VP_ANDROID_SAFE_AREA %d %d %d %d' % area
                    for area in self.safe_area_log)
            if args[:3] == ('shell', 'cmd', 'overlay'):
                if args[3] == 'list':
                    if self.list_fails:
                        raise RuntimeError('overlay command unavailable')
                    return '\n'.join(
                        f"[{'x' if enabled else ' '}] {package}"
                        for package, enabled in sorted(self.overlays.items()))
                if args[3] == 'enable-exclusive':
                    if self.enable_fails:
                        raise RuntimeError('overlay rejected')
                    target = args[-1]
                    if target not in self.overlays:
                        raise RuntimeError('unknown overlay')
                    for package in self.overlays:
                        self.overlays[package] = package == target
                    if self.changes_safe_area:
                        self.safe_area = (0, 0, 1280, 680)
                    return ''
                if args[3] == 'disable':
                    if not self.disable_ignored and args[-1] in self.overlays:
                        self.overlays[args[-1]] = False
                    if not self.disable_ignored:
                        self.safe_area = (0, 0, 1280, 720)
                    return ''
            return ''

        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20}

    def test_cutout_is_probed_rotated_and_restored(self):
        fake = self.Fake()
        target = smoke.choose_cutout_emulation(fake.overlays)
        with patch.object(smoke.time, 'sleep'), \
                patch.object(smoke, 'relaunch_emulator_game') as relaunch, \
                redirect_stdout(io.StringIO()) as output:
            self.assertTrue(smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused')))
        self.assertEqual(relaunch.call_count, 2)
        self.assertIn('safe area changed', output.getvalue())
        self.assertTrue(all(not enabled for enabled in fake.overlays.values()))
        self.assertEqual((fake.accel, fake.user), ('1', '0'))
        self.assertIn(
            ('shell', 'cmd', 'overlay', 'enable-exclusive', '--category', target),
            fake.calls)
        self.assertIn(('shell', 'cmd', 'overlay', 'disable', target), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        for name in ('13-cutout.png', '14-cutout-rotation-90.png',
                     '14-cutout-rotation-270.png', '15-cutout-landscape-restored.png',
                     '16-cutout-restored.png'):
            self.assertTrue(any(name in path for path in screenshots), name)

    def test_unavailable_probe_or_overlay_is_skipped_without_writes(self):
        for fake in (self.Fake(overlays={}), self.Fake(list_fails=True)):
            with patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()) as output:
                self.assertFalse(smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused')))
            self.assertIn('skipped', output.getvalue())
            self.assertFalse(any(
                call[:3] == ('shell', 'cmd', 'overlay') and call[3] != 'list'
                for call in fake.calls))
            self.assertFalse(any(call[0] == 'screenshot' for call in fake.calls))

    def test_failed_overlay_enable_restores_and_propagates(self):
        fake = self.Fake(enable_fails=True)
        target = smoke.choose_cutout_emulation(fake.overlays)
        with patch.object(smoke.time, 'sleep'), patch.object(smoke, 'relaunch_emulator_game'):
            with self.assertRaisesRegex(RuntimeError, 'overlay rejected'):
                smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused'))
        self.assertTrue(all(not enabled for enabled in fake.overlays.values()))
        self.assertIn(('shell', 'cmd', 'overlay', 'disable', target), fake.calls)
        self.assertFalse(any(call[0] == 'screenshot' for call in fake.calls))

    def test_failed_overlay_restore_is_loud(self):
        fake = self.Fake(disable_ignored=True)
        target = smoke.choose_cutout_emulation(fake.overlays)
        with patch.object(smoke.time, 'sleep'), patch.object(smoke, 'relaunch_emulator_game'):
            with self.assertRaisesRegex(RuntimeError, 'not restored'):
                smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused'))
        self.assertTrue(fake.overlays[target])

    def test_guard_failure_before_probe_or_mutation(self):
        fake = self.Fake(fail_guard=1)
        with self.assertRaisesRegex(RuntimeError, 'not emulator'):
            smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused'))
        self.assertFalse(any(call[:3] == ('shell', 'cmd', 'overlay') for call in fake.calls))
        fake = self.Fake(fail_guard=2)
        with self.assertRaisesRegex(RuntimeError, 'not emulator'):
            smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused'))
        self.assertFalse(any(
            call[:3] == ('shell', 'cmd', 'overlay') and call[3] != 'list'
            for call in fake.calls))

    def test_overlay_parser_is_strict(self):
        listing = '\n'.join((
            'com.android.internal.display.cutout.emulation.corner',
            f'[ ] {self.corner}',
            f'[x] {self.tall}',
            '[x] com.android.internal.display.cutout.emulation.evil;reboot',
            '[x] com.example.unrelated',
        ))
        self.assertEqual(
            smoke.parse_emulator_cutout_overlays(listing),
            {self.corner: False, self.tall: True})


class EmulatorGameWaitTests(unittest.TestCase):
    def test_waits_through_transient_relaunch(self):
        class Flaky:
            def __init__(self):
                self.attempts = 0

            def require_running(self):
                self.attempts += 1
                if self.attempts < 3:
                    raise RuntimeError('activity is relaunching')

        fake = Flaky()
        with patch.object(smoke.time, 'sleep') as sleep:
            smoke.wait_for_emulator_game(fake, timeout=10)
        self.assertEqual(fake.attempts, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_timeout_reraises_last_liveness_failure(self):
        class Missing:
            def require_running(self):
                raise RuntimeError('process absent')

        with patch.object(smoke.time, 'monotonic', side_effect=[100, 131]):
            with self.assertRaisesRegex(RuntimeError, 'process absent'):
                smoke.wait_for_emulator_game(Missing(), timeout=30)


class RotationTouchTests(unittest.TestCase):
    class Fake:
        def __init__(self, *, pauses=True):
            self.paused = False
            self.pauses = pauses
            self.calls = []

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[:3] == ('shell', 'input', 'touchscreen') and self.pauses:
                self.paused = True
            elif args[:3] == ('shell', 'input', 'keyevent'):
                self.paused = False
            return ''

        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20,
                    'mean': 0.2 if self.paused else 0.5}

    def test_pause_center_matches_safe_layout(self):
        self.assertEqual(smoke.pause_button_center((0, 0, 1280, 720)), (1195, 47))
        self.assertEqual(smoke.pause_button_center((100, 50, 1000, 600)), (1015, 97))
        with self.assertRaisesRegex(RuntimeError, 'no room'):
            smoke.pause_button_center((0, 0, 0, 0))

    def test_rotation_touch_pauses_and_resumes(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'):
            smoke.exercise_emulator_rotation_touch(
                fake, Path('/tmp/unused'), 90,
                {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5})
        self.assertIn(
            ('shell', 'input', 'touchscreen', 'tap', '1195', '47'), fake.calls)
        self.assertIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_BACK'), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        self.assertTrue(any('rotation-90-paused.png' in path for path in screenshots))
        self.assertTrue(any('rotation-90-resumed.png' in path for path in screenshots))

    def test_rotation_touch_fails_if_pause_does_not_render(self):
        fake = self.Fake(pauses=False)
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'darker overlay'):
                smoke.exercise_emulator_rotation_touch(
                    fake, Path('/tmp/unused'), 270,
                    {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5})


class PauseLayoutMarkerTests(unittest.TestCase):
    def test_parser_accepts_only_bounded_control_geometry(self):
        log = '\n'.join((
            'I/godot: VP_ANDROID_PAUSE_LAYOUT MONITOR 500 380 220 54 RESUME 530 500 220 64',
            'I/godot: VP_ANDROID_PAUSE_LAYOUT MONITOR 0 0 999999 54 RESUME 0 0 1 1',
            'I/godot: VP_ANDROID_PAUSE_LAYOUT MONITOR 1 2 3 4 RESUME 5 6 7',
            'I/godot: VP_ANDROID_PAUSE_LAYOUT MONITOR 1 2 3 4 RESUME 5 6 7 8 trailing',
        ))
        self.assertEqual(
            smoke.parse_pause_layout_markers(log),
            [((500, 380, 220, 54), (530, 500, 220, 64)),
             ((1, 2, 3, 4), (5, 6, 7, 8))])


class SystemUIInterruptionTests(unittest.TestCase):
    class Process:
        def __init__(self):
            self.done = False

        def poll(self):
            return 0 if self.done else None

        def wait(self, timeout=None):
            self.done = True
            return 0

        def terminate(self):
            self.done = True

        def kill(self):
            self.done = True

    class Fake:
        def __init__(self, *, restart=False, fail_guard=0, auto_pause=True):
            self.restart, self.fail_guard = restart, fail_guard
            self.auto_pause = auto_pause
            self.pid, self.paused, self.shade = '101', False, False
            self.adb = 'adb'
            self.guards = 0
            self.calls = []

        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard:
                raise RuntimeError('not emulator')

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args == ('shell', 'pidof', smoke.PACKAGE):
                return self.pid
            if args[:3] == ('shell', 'cmd', 'statusbar'):
                if args[-1] == 'expand-notifications':
                    self.shade = True
                    self.paused = self.auto_pause
                    if self.restart:
                        self.pid = '202'
                else:
                    self.shade = False
                return ''
            if args[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_BACK'):
                self.paused = False
            return ''

        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20,
                    'mean': 0.2 if self.paused else 0.5}

    def test_notification_shade_interrupts_touch_and_restores(self):
        fake = self.Fake()
        process = self.Process()
        with patch.object(smoke.subprocess, 'Popen', return_value=process) as popen, \
                patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()) as output:
            smoke.probe_emulator_system_ui_interruption(
                fake, Path('/tmp/unused'))
        popen.assert_called_once()
        self.assertFalse(fake.shade)
        self.assertIn('auto-paused', output.getvalue())
        self.assertIn(
            ('shell', 'cmd', 'statusbar', 'expand-notifications'), fake.calls)
        self.assertIn(
            ('shell', 'cmd', 'statusbar', 'collapse'), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        for name in ('12f-system-ui-before.png',
                     '12g-system-ui-paused.png',
                     '12h-system-ui-resumed.png'):
            self.assertTrue(any(name in path for path in screenshots), name)

    def test_notification_shade_without_auto_pause_is_explicitly_skipped(self):
        fake = self.Fake(auto_pause=False)
        process = self.Process()
        with patch.object(smoke.subprocess, 'Popen', return_value=process), \
                patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()) as output:
            self.assertFalse(smoke.probe_emulator_system_ui_interruption(
                fake, Path('/tmp/unused')))
        self.assertFalse(fake.shade)
        self.assertIn('skipped', output.getvalue())
        self.assertNotIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_BACK'), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        self.assertTrue(any(
            '12g-system-ui-paused.png' in path for path in screenshots))
        self.assertFalse(any(
            '12h-system-ui-resumed.png' in path for path in screenshots))

    def test_interruption_requires_same_process_and_emulator(self):
        fake = self.Fake(restart=True)
        with patch.object(smoke.subprocess, 'Popen', return_value=self.Process()), \
                patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'restarted'):
                smoke.probe_emulator_system_ui_interruption(
                    fake, Path('/tmp/unused'))
        self.assertFalse(fake.shade)
        fake = self.Fake(fail_guard=1)
        with patch.object(smoke.subprocess, 'Popen') as popen:
            with self.assertRaisesRegex(RuntimeError, 'not emulator'):
                smoke.probe_emulator_system_ui_interruption(
                    fake, Path('/tmp/unused'))
        popen.assert_not_called()


class FrameMonitorEmulatorTests(unittest.TestCase):
    class Fake:
        def __init__(self):
            self.log = '\n'.join((
                'I/godot: VP_ANDROID_SAFE_AREA 0 0 1280 720',
                'I/godot: VP_ANDROID_PAUSE_LAYOUT MONITOR 500 380 220 54 RESUME 530 500 220 64',
            ))
            self.paused = False
            self.enabled = False
            self.ready = False
            self.calls = []

        def require_emulator(self):
            self.calls.append(('guard',))

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[0] == 'logcat':
                return self.log
            if args[:3] == ('shell', 'input', 'touchscreen'):
                point = (int(args[-2]), int(args[-1]))
                if point == (610, 407):
                    self.enabled = not self.enabled
                    self.log += ('\nVP_ANDROID_FRAME_MONITOR_ENABLED' if self.enabled
                                 else '\nVP_ANDROID_FRAME_MONITOR_DISABLED')
                elif point == (1195, 47):
                    self.paused = True
                return ''
            if args[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_BACK'):
                self.paused = False
                if self.enabled and not self.ready:
                    self.ready = True
                    self.log += '\nVP_ANDROID_FRAME_MONITOR_READY'
                return ''
            return ''

        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20,
                    'mean': 0.2 if self.paused else 0.5}

    def test_frame_monitor_toggles_and_reports_real_samples(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()) as output:
            smoke.exercise_emulator_frame_monitor(fake, Path('/tmp/unused'))
        self.assertFalse(fake.enabled)
        self.assertTrue(fake.ready)
        self.assertIn('not a frame-pacing test', output.getvalue())
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        for name in ('12a-frame-monitor-before.png',
                     '12a-frame-monitor-paused-start.png',
                     '12b-frame-monitor-resumed.png',
                     '12c-frame-monitor.png',
                     '12d-frame-monitor-paused.png',
                     '12e-frame-monitor-disabled.png'):
            self.assertTrue(any(name in path for path in screenshots), name)

    def test_frame_monitor_requires_valid_toggle_geometry(self):
        fake = self.Fake()
        fake.log = fake.log.replace('MONITOR 500 380 220 54', 'MONITOR 2000 380 220 54')
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'outside'):
                smoke.exercise_emulator_frame_monitor(fake, Path('/tmp/unused'))
        self.assertFalse(any(
            call[:3] == ('shell', 'input', 'touchscreen')
            for call in fake.calls))


class RotationLifecycleTests(unittest.TestCase):
    class Fake:
        def __init__(self, *, restarts=False, pauses=True, fail_guard=False,
                     initially_paused=False):
            self.restarts, self.pauses, self.fail_guard = restarts, pauses, fail_guard
            self.paused = initially_paused
            self.pid = '101'
            self.calls = []

        def require_emulator(self):
            self.calls.append(('guard',))
            if self.fail_guard:
                raise RuntimeError('not emulator')

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[:4] == ('shell', 'input', 'keyevent', 'KEYCODE_HOME'):
                if self.pauses:
                    self.paused = True
            elif args[:3] == ('shell', 'input', 'keyevent'):
                self.paused = False
            elif args[:3] == ('shell', 'am', 'start'):
                if self.restarts:
                    self.pid = '202'
                return 'Status: ok'
            elif args == ('shell', 'pidof', smoke.PACKAGE):
                return self.pid
            return ''

        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20,
                    'mean': 0.2 if self.paused else 0.5}

    def test_background_return_preserves_process_and_restores_game(self):
        fake = self.Fake()
        before = {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5}
        with patch.object(smoke.time, 'sleep'):
            result = smoke.exercise_emulator_rotation_lifecycle(
                fake, Path('/tmp/unused'), 90, before)
        self.assertEqual(result['mean'], 0.5)
        self.assertIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_HOME'), fake.calls)
        self.assertTrue(any(
            call[:3] == ('shell', 'am', 'start') for call in fake.calls))
        self.assertIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_BACK'), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        self.assertTrue(any(
            'rotation-90-background-paused.png' in path for path in screenshots))
        self.assertTrue(any(
            'rotation-90-foreground-resumed.png' in path for path in screenshots))

    def test_background_while_paused_stays_paused_without_back(self):
        fake = self.Fake(initially_paused=True)
        paused_before = {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5}
        with patch.object(smoke.time, 'sleep'):
            result = smoke.exercise_emulator_paused_lifecycle(
                fake, Path('/tmp/unused'), 270, paused_before)
        self.assertEqual(result['mean'], 0.2)
        self.assertIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_HOME'), fake.calls)
        self.assertNotIn(
            ('shell', 'input', 'keyevent', 'KEYCODE_BACK'), fake.calls)
        screenshots = [call[1] for call in fake.calls if call[0] == 'screenshot']
        self.assertTrue(any(
            'rotation-paused-270-background.png' in path
            for path in screenshots))

    def test_background_return_requires_same_process(self):
        fake = self.Fake(restarts=True)
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'restarted'):
                smoke.exercise_emulator_rotation_lifecycle(
                    fake, Path('/tmp/unused'), 270,
                    {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5})

    def test_background_return_requires_auto_pause_and_emulator(self):
        fake = self.Fake(pauses=False)
        with patch.object(smoke.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'darker overlay'):
                smoke.exercise_emulator_rotation_lifecycle(
                    fake, Path('/tmp/unused'), 90,
                    {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5})
        fake = self.Fake(fail_guard=True)
        with self.assertRaisesRegex(RuntimeError, 'not emulator'):
            smoke.exercise_emulator_rotation_lifecycle(
                fake, Path('/tmp/unused'), 90,
                {'width': 1280, 'height': 720, 'colors': 20, 'mean': 0.5})
        self.assertFalse(any(call[0] == 'shell' for call in fake.calls))


class SafeAreaMarkerTests(unittest.TestCase):
    def test_parser_accepts_only_bounded_geometry(self):
        log = '\n'.join((
            'I/godot: VP_ANDROID_SAFE_AREA 0 0 1280 720',
            'I/godot: VP_ANDROID_SAFE_AREA -1 2 3 4 trailing data',
            'I/godot: VP_ANDROID_SAFE_AREA 1 2 3 999999',
            'I/godot: unrelated private text',
        ))
        self.assertEqual(
            smoke.parse_safe_area_markers(log),
            [(0, 0, 1280, 720), (-1, 2, 3, 4)])
        smoke.require_valid_safe_area((0, 0, 1280, 720), 1280, 720, 'baseline')
        smoke.require_valid_safe_area((20, 10, 1240, 680), 1280, 720, 'cutout')
        for area in ((-1, 0, 10, 10), (0, 0, 0, 10),
                     (0, 0, 1281, 720), (0, 0, 1280, 721)):
            with self.assertRaisesRegex(RuntimeError, 'outside'):
                smoke.require_valid_safe_area(area, 1280, 720, 'invalid')

    def test_cutout_must_change_safe_area_and_restore_it(self):
        fake = EmulatorCutoutTests.Fake()
        with patch.object(smoke.time, 'sleep'), \
                patch.object(smoke, 'relaunch_emulator_game'), \
                redirect_stdout(io.StringIO()) as output:
            self.assertTrue(smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused')))
        self.assertIn('(0, 0, 1280, 720)', output.getvalue())
        self.assertIn('(0, 0, 1280, 680)', output.getvalue())
        fake = EmulatorCutoutTests.Fake(changes_safe_area=False)
        with patch.object(smoke.time, 'sleep'), \
                patch.object(smoke, 'relaunch_emulator_game'), \
                redirect_stdout(io.StringIO()) as output:
            self.assertFalse(smoke.exercise_emulator_cutout_insets(fake, Path('/tmp/unused')))
        self.assertIn('did not expose a usable cutout inset check', output.getvalue())
        self.assertTrue(all(not enabled for enabled in fake.overlays.values()))
        self.assertFalse(any(call[0] == 'screenshot' for call in fake.calls))


class EmulatorRelaunchTests(unittest.TestCase):
    class Fake:
        def __init__(self, *, launch='Status: ok'):
            self.launch = launch
            self.calls, self.guards, self.log_reads = [], 0, 0

        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))

        def require_running(self):
            self.calls.append(('focused',))

        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[0] == 'logcat':
                self.log_reads += 1
                return 'VP_ANDROID_RENDER_READY' * (self.log_reads - 1)
            if args[:3] == ('shell', 'am', 'start'):
                return self.launch
            return ''

    def test_relaunch_force_stops_then_waits_for_fresh_render(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'):
            smoke.relaunch_emulator_game(fake)
        force_stop = fake.calls.index(('shell', 'am', 'force-stop', smoke.PACKAGE))
        start = next(i for i, call in enumerate(fake.calls)
                     if call[:3] == ('shell', 'am', 'start'))
        self.assertLess(force_stop, start)
        self.assertGreaterEqual(fake.log_reads, 2)
        self.assertEqual(fake.guards, 3)

    def test_relaunch_rejects_failed_launch(self):
        fake = self.Fake(launch='Error: activity not started')
        with self.assertRaisesRegex(RuntimeError, 'did not report success'):
            smoke.relaunch_emulator_game(fake)


class ErrorStageTests(unittest.TestCase):
    def test_error_stage_tracks_totals_and_deltas(self):
        class Fake:
            def __init__(self):
                self.calls = 0

            def run(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return 'E/godot: ERROR: one\nE/godot:    at: texture_free (source.cpp:1)\n'
                return ('E/godot: ERROR: one\nE/godot:    at: texture_free (source.cpp:1)\n'
                        'E/godot: ERROR: two\nE/godot: ERROR: three\n')

        with tempfile.TemporaryDirectory() as tmp:
            stage_file = Path(tmp) / 'stages.txt'
            emu = Fake()
            count = smoke.record_error_stage(emu, stage_file, 'first', 0)
            self.assertEqual(count, 1)
            count = smoke.record_error_stage(emu, stage_file, 'second', count)
            self.assertEqual(count, 3)
            text = stage_file.read_text()
        self.assertIn('STAGE first: total=1 delta=1', text)
        self.assertIn('STAGE second: total=3 delta=2', text)
        self.assertIn('ERROR E/godot: ERROR: two', text)

    def test_error_stage_bounds_context_and_keeps_all_summaries(self):
        class Fake:
            def __init__(self):
                self.calls = 0

            def run(self, *args, **kwargs):
                self.calls += 1
                return ''.join(
                    f'E/godot: ERROR: synthetic {index}\n'
                    f'E/godot:    at: {"x" * 2000} (source.cpp:{index})\n'
                    for index in range(self.calls * 10))

        with tempfile.TemporaryDirectory() as tmp:
            stage_file = Path(tmp) / 'stages.txt'
            emu = Fake()
            count = 0
            for index in range(10):
                count = smoke.record_error_stage(emu, stage_file, f'stage{index}', count)
            text = stage_file.read_text()
        self.assertEqual(count, 100)
        self.assertEqual(text.count('STAGE stage'), 10)
        self.assertEqual(text.count('ERROR E/godot'), 30)
        self.assertIn('STAGE stage9: total=100 delta=10', text)
        self.assertLess(len(text.encode()), 64 * 1024)

    def test_error_stage_log_failure_does_not_raise(self):
        class Fake:
            def run(self, *args, **kwargs):
                raise RuntimeError('log unavailable')

        with tempfile.TemporaryDirectory() as tmp:
            stage_file = Path(tmp) / 'stages.txt'
            count = smoke.record_error_stage(Fake(), stage_file, 'rotation', 7)
            self.assertEqual(count, 7)
            self.assertIn('logcat unavailable', stage_file.read_text())


class FailureDiagnosticsTests(unittest.TestCase):
    def test_log_command_failures_do_not_abort_remaining_diagnostics(self):
        class Fake:
            def require_emulator(self):
                pass

            def run(self, *args, **kwargs):
                if args[0] == 'logcat':
                    raise RuntimeError('log unavailable')
                return ''

        with tempfile.TemporaryDirectory() as tmp:
            screenshot = Path(tmp) / 'last.png'
            screenshot.write_bytes(png())
            with patch.object(smoke, 'Emulator', return_value=Fake()), \
                    redirect_stdout(io.StringIO()) as output:
                smoke.failure_diagnostics('adb', screenshot)
            report = Path(tmp) / 'failure-diagnostics.txt'
            self.assertTrue(report.is_file())
            self.assertIn('Godot errors:', report.read_text())
        text = output.getvalue()
        self.assertIn('Emulator-only Godot first', text)
        self.assertIn('Emulator-only engine log unavailable: log unavailable', text)
        self.assertIn('game process present', text)

    def test_error_gate_lines_are_saved_for_artifact_upload(self):
        class Fake:
            def require_emulator(self):
                pass

            def run(self, *args, **kwargs):
                if args[0] == 'logcat' and '-s' in args:
                    return 'I/godot: ready\nE/godot: ERROR: synthetic failure\n'
                if args[0] == 'logcat':
                    return ''
                if args == ('shell', 'pidof', smoke.PACKAGE):
                    return '123'
                return ''

        with tempfile.TemporaryDirectory() as tmp:
            screenshot = Path(tmp) / 'last.png'
            screenshot.write_bytes(png())
            with patch.object(smoke, 'Emulator', return_value=Fake()), \
                    redirect_stdout(io.StringIO()) as output:
                smoke.failure_diagnostics('adb', screenshot)
            report = (Path(tmp) / 'failure-diagnostics.txt').read_text()
        self.assertIn('Godot errors: E/godot: ERROR: synthetic failure', report)
        self.assertIn('Emulator-only Godot errors:', output.getvalue())
        self.assertIn('::error::Emulator-only Godot runtime error: E/godot: ERROR: synthetic failure',
                      output.getvalue())

    def test_failure_report_surfaces_error_stage(self):
        class Fake:
            def require_emulator(self):
                pass

            def run(self, *args, **kwargs):
                if args[0] == 'logcat' and '-s' in args:
                    return 'E/godot: ERROR: synthetic failure\n'
                if args[0] == 'logcat':
                    return ''
                return ''

        with tempfile.TemporaryDirectory() as tmp:
            screenshot = Path(tmp) / 'last.png'
            screenshot.write_bytes(png())
            (Path(tmp) / 'godot-error-stages.txt').write_text(
                'STAGE rotation/touch/lifecycle: total=1 delta=1\n')
            with patch.object(smoke, 'Emulator', return_value=Fake()), \
                    redirect_stdout(io.StringIO()) as output:
                smoke.failure_diagnostics('adb', screenshot)
            report = (Path(tmp) / 'failure-diagnostics.txt').read_text()
        self.assertIn('::error::Emulator Godot error stage: STAGE rotation/touch/lifecycle: total=1 delta=1',
                      output.getvalue())
        self.assertIn('Godot error stages: STAGE rotation/touch/lifecycle: total=1 delta=1', report)

    def test_oversized_stage_file_still_surfaces_tail_summary(self):
        class Fake:
            def require_emulator(self):
                pass

            def run(self, *args, **kwargs):
                if args[0] == 'logcat' and '-s' in args:
                    return 'E/godot: ERROR: synthetic failure\n'
                if args[0] == 'logcat':
                    return ''
                return ''

        with tempfile.TemporaryDirectory() as tmp:
            screenshot = Path(tmp) / 'last.png'
            screenshot.write_bytes(png())
            (Path(tmp) / 'godot-error-stages.txt').write_text(
                'x' * (70 * 1024) + '\nSTAGE cutout probe: total=119 delta=119\n')
            with patch.object(smoke, 'Emulator', return_value=Fake()), \
                    redirect_stdout(io.StringIO()) as output:
                smoke.failure_diagnostics('adb', screenshot)
            report = (Path(tmp) / 'failure-diagnostics.txt').read_text()
        self.assertIn('::error::Emulator Godot error stage: STAGE cutout probe: total=119 delta=119',
                      output.getvalue())
        self.assertIn('Godot error stages: STAGE cutout probe: total=119 delta=119', report)

    def test_failure_error_annotations_are_bounded_and_sanitized(self):
        class Fake:
            def require_emulator(self):
                pass

            def run(self, *args, **kwargs):
                if args[0] == 'logcat' and '-s' in args:
                    return '\n'.join(
                        f'E/godot: ERROR: synthetic {index} % \u0001' for index in range(6))
                if args[0] == 'logcat':
                    return ''
                return ''

        with tempfile.TemporaryDirectory() as tmp:
            screenshot = Path(tmp) / 'last.png'
            screenshot.write_bytes(png())
            with patch.object(smoke, 'Emulator', return_value=Fake()), \
                    redirect_stdout(io.StringIO()) as output:
                smoke.failure_diagnostics('adb', screenshot)
        text = output.getvalue()
        error_lines = [line for line in text.splitlines()
                       if line.startswith('::error::Emulator-only Godot runtime error:')]
        self.assertEqual(len(error_lines), 3)
        self.assertIn('synthetic 0 %25', error_lines[0])
        self.assertIn('synthetic 2', error_lines[2])
        self.assertNotIn('synthetic 3', '\n'.join(error_lines))
        self.assertNotIn('\u0001', text)

    def test_error_context_includes_source_lines(self):
        log = (
            'I/godot: starting\n'
            'E/godot: ERROR: Parameter "t" is null.\n'
            'E/godot:    at: texture_free (drivers/gles3/storage/texture_storage.cpp:762)\n'
            'E/godot: unrelated next line\n'
            'E/godot: ERROR: another failure\n'
        )
        contexts = smoke.godot_error_context(log)
        self.assertEqual(len(contexts), 2)
        self.assertIn('texture_free', contexts[0])
        self.assertNotIn('unrelated next line', contexts[0])
        self.assertEqual(contexts[1], 'E/godot: ERROR: another failure')

class CIHarnessTests(unittest.TestCase):
    def test_workflows_use_unittest_discovery(self):
        root = Path(__file__).resolve().parents[1]
        for name in ('android-debug.yml', 'mobile-tests.yml'):
            text = (root / '.github' / 'workflows' / name).read_text()
            self.assertIn('python3 -m unittest discover -s tests', text)
            self.assertNotRegex(text, r'python3 tests/test_[A-Za-z0-9_]+\.py')


if __name__ == '__main__':
    unittest.main()


if __name__ == '__main__':
    unittest.main()
