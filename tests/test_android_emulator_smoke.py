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
        def __init__(self, *, fail_guard=0, bad_screenshot=False):
            self.calls, self.guards, self.fail_guard = [], 0, fail_guard
            self.accel, self.user, self.sensor_rotation = '1', '0', 90
            self.rotation, self.bad_screenshot = 90, bad_screenshot
        def require_emulator(self):
            self.guards += 1
            self.calls.append(('guard',))
            if self.guards == self.fail_guard: raise RuntimeError('not emulator')
        def require_running(self): self.calls.append(('focused',))
        def run(self, *args, **kwargs):
            self.calls.append(args)
            if args[:3] == ('shell', 'dumpsys', 'window'):
                return ('WINDOW MANAGER DISPLAY CONTENTS\n'
                        '  Display: mDisplayId=0 init=1080x2400 cur=2400x1080\n'
                        f'    mRotation=ROTATION_{self.rotation}\n'
                        '  Display: mDisplayId=2 init=1080x1920\n'
                        '    mRotation=ROTATION_0\n')
            if args[:3] == ('shell', 'settings', 'get'):
                return self.accel if args[-1] == 'accelerometer_rotation' else self.user
            if args[:3] == ('shell', 'settings', 'put'):
                key, value = args[-2:]
                if key == 'accelerometer_rotation':
                    self.accel = value
                    if value == '1': self.rotation = self.sensor_rotation
                else:
                    self.user = value
                    if self.accel == '0': self.rotation = int(value) * 90
                return ''
            return ''
        def screenshot(self, path):
            self.calls.append(('screenshot', str(path)))
            return {'width': 1280, 'height': 720, 'colors': 20 if not self.bad_screenshot else 1}

    def test_parser_extracts_only_one_primary_display_rotation(self):
        dump = ('Display: mDisplayId=2\n  mRotation=ROTATION_0\n'
                'Display: mDisplayId=0\n  mRotation=ROTATION_270\n')
        self.assertEqual(smoke.parse_primary_display_rotation(dump), 270)
        for invalid in ('', 'Display: mDisplayId=0\n mRotation=ROTATION_45',
                        'Display: mDisplayId=0\n mRotation=ROTATION_0\n mRotation=ROTATION_90',
                        'Display: mDisplayId=2\n mRotation=ROTATION_90'):
            self.assertIsNone(smoke.parse_primary_display_rotation(invalid))

    def test_rotation_switches_and_restores_only_fixed_emulator_settings(self):
        fake = self.Fake()
        with patch.object(smoke.time, 'sleep'), redirect_stdout(io.StringIO()):
            smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        puts = [call[-2:] for call in fake.calls if call[:3] == ('shell', 'settings', 'put')]
        self.assertEqual(puts, [
            ('accelerometer_rotation', '0'), ('user_rotation', '3'),
            ('accelerometer_rotation', '0'), ('user_rotation', '0'),
            ('accelerometer_rotation', '1')])
        self.assertEqual(fake.rotation, 90)
        self.assertEqual(fake.accel, '1')
        self.assertEqual(fake.user, '0')
        self.assertEqual(fake.guards, 4)
        self.assertEqual(sum(call[0] == 'screenshot' for call in fake.calls), 2)

    def test_refuses_non_landscape_unknown_settings_and_guard_failures(self):
        for rotation, accel, user in [(0, '1', '0'), (90, '2', '0'), (90, '1', '9')]:
            fake = self.Fake()
            fake.rotation, fake.accel, fake.user = rotation, accel, user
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
            with self.assertRaisesRegex(RuntimeError, 'alternate landscape'):
                smoke.exercise_emulator_landscape_rotation(fake, Path('/tmp/unused'))
        self.assertEqual(fake.accel, '1')
        self.assertEqual(fake.user, '0')
        self.assertEqual(fake.rotation, 90)
        self.assertEqual(sum(call[:3] == ('shell', 'settings', 'put') for call in fake.calls), 5)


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


if __name__ == '__main__':
    unittest.main()
