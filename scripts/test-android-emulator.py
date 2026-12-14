#!/usr/bin/env python3
"""Smoke-test the debug APK on the disposable CI emulator only, not a phone."""
from __future__ import annotations
import argparse
import configparser
import base64
import hashlib
import os
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

SERIAL = 'emulator-5554'
PACKAGE = 'org.vicepatrol.mobile'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'


def summarize_png(png: bytes, *, thumbnail: bool = False) -> dict:
    """Read Android's 8-bit RGB/RGBA screencap and sample its center.

    Checks chunk CRCs and bounds; no external Python image library is needed.
    This tests coarse visual changes, not visual correctness or device FPS.
    """
    if not png.startswith(PNG_MAGIC) or len(png) > 50_000_000:
        raise ValueError('invalid PNG')
    pos, size, packed, seen_end = 8, None, bytearray(), False
    while pos + 12 <= len(png):
        length = struct.unpack_from('>I', png, pos)[0]
        if length > 50_000_000 or pos + 12 + length > len(png):
            raise ValueError('invalid PNG chunk length')
        kind = png[pos + 4:pos + 8]
        chunk = png[pos + 8:pos + 8 + length]
        crc = struct.unpack_from('>I', png, pos + 8 + length)[0]
        if zlib.crc32(kind + chunk) & 0xffffffff != crc:
            raise ValueError('invalid PNG CRC')
        if kind == b'IHDR':
            if size is not None or length != 13:
                raise ValueError('invalid PNG header')
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', chunk)
            if not (400 <= width <= 4096 and 300 <= height <= 4096 and depth == 8 and color in (2, 6) and compression == filtering == interlace == 0):
                raise ValueError('unsupported screenshot format or dimensions')
            size = (width, height, 3 if color == 2 else 4)
        elif kind == b'IDAT':
            if size is None:
                raise ValueError('PNG data before header')
            packed.extend(chunk)
        elif kind == b'IEND':
            seen_end = True
            break
        pos += length + 12
    if size is None or not seen_end or not packed:
        raise ValueError('incomplete PNG')
    width, height, bpp = size
    stride = width * bpp
    expected = (stride + 1) * height
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, expected + 1)
    if len(raw) != expected or not decoder.eof:
        raise ValueError('invalid PNG pixel data')
    prev = bytearray(stride)
    colors = set()
    total, count = 0, 0
    thumb_rows = []
    thumb_y = {y * height // 90 for y in range(90)} if thumbnail else set()
    for y in range(height):
        start = y * (stride + 1)
        mode = raw[start]
        source = raw[start + 1:start + 1 + stride]
        row = bytearray(stride)
        for i, value in enumerate(source):
            left = row[i - bpp] if i >= bpp else 0
            up = prev[i]
            upper_left = prev[i - bpp] if i >= bpp else 0
            if mode == 0:
                predictor = 0
            elif mode == 1:
                predictor = left
            elif mode == 2:
                predictor = up
            elif mode == 3:
                predictor = (left + up) // 2
            elif mode == 4:
                p = left + up - upper_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upper_left)
                predictor = left if pa <= pb and pa <= pc else up if pb <= pc else upper_left
            else:
                raise ValueError('unsupported PNG filter')
            row[i] = (value + predictor) & 255
        if height * 30 // 100 <= y < height * 65 // 100 and y % 8 == 0:
            for x in range(width * 30 // 100, width * 70 // 100, 8):
                r, g, b = row[x*bpp:x*bpp+3]
                total += r + g + b
                count += 1
                colors.add((r // 8, g // 8, b // 8))
        if y in thumb_y:
            tiny = bytearray([0])
            for tx in range(160):
                sx = tx * width // 160
                # 4-bit color quantization keeps CI annotations small.
                tiny.extend((v & 0xf0) for v in row[sx*bpp:sx*bpp+3])
            thumb_rows.append(bytes(tiny))
        prev = row
    if not count:
        raise ValueError('empty screenshot sample')
    report = {'width': width, 'height': height, 'mean': total / (count * 3 * 255), 'colors': len(colors)}
    if thumbnail:
        def chunk(kind: bytes, payload: bytes) -> bytes:
            return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff)
        header = struct.pack('>IIBBBBB', 160, 90, 8, 2, 0, 0, 0)
        report['thumbnail'] = PNG_MAGIC + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(b''.join(thumb_rows))) + chunk(b'IEND', b'')
    return report


def godot_error_lines(log: str) -> list[str]:
    # Android's log prefix may precede the engine message. Warnings are not
    # errors, but Godot can log script/shader errors while remaining alive.
    return [line for line in log.splitlines() if re.search(r'SCRIPT ERROR:|Parse Error:|\bERROR:', line)]


def godot_error_context(log: str, limit: int = 3) -> list[str]:
    # Include the source/stack lines immediately following an error so a CI
    # annotation identifies the engine failure, not only its generic first line.
    lines = log.splitlines()
    contexts = []
    for index, line in enumerate(lines):
        if not re.search(r'SCRIPT ERROR:|Parse Error:|\bERROR:', line):
            continue
        context = [line]
        for following in lines[index + 1:index + 4]:
            if re.search(r'\bat:|<C\+\+ Source>|<Stack Trace>', following):
                context.append(following)
            else:
                break
        contexts.append(' | '.join(context))
        if len(contexts) >= limit:
            break
    return contexts


class Emulator:
    def __init__(self, adb: str):
        self.adb = adb

    def run(self, *args: str, binary: bool = False, timeout: int = 60):
        result = subprocess.run([self.adb, '-s', SERIAL, *args], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False)
        if result.returncode:
            raise RuntimeError('adb command failed: ' + ' '.join(args[:3]))
        return result.stdout if binary else result.stdout.decode('utf-8', 'replace').strip()

    def require_emulator(self) -> None:
        if self.run('shell', 'getprop', 'ro.kernel.qemu') != '1':
            raise RuntimeError('selected target is not the expected Android emulator')

    def require_running(self) -> None:
        if not self.run('shell', 'pidof', PACKAGE):
            raise RuntimeError('game process is not running')
        focus = self.run('shell', 'dumpsys', 'window')
        focus_lines = [line.strip() for line in focus.splitlines() if 'mCurrentFocus=' in line]
        if not any(PACKAGE in line for line in focus_lines):
            # Disposable emulator only; publish enough context to diagnose a
            # permission dialog or unexpected window when CI logs are blocked.
            for line in focus_lines[:2]:
                safe = ''.join(c for c in line if c.isascii() and (c.isalnum() or c in ' ={}./_:-'))
                print(f'::notice::Emulator current focus: {safe[:220]}')
            raise RuntimeError('game window is not in focus')

    def screenshot(self, path: Path, *, emit_thumbnail: bool = False) -> dict:
        png = self.run('exec-out', 'screencap', '-p', binary=True)
        report = summarize_png(png, thumbnail=emit_thumbnail)
        path.write_bytes(png)
        print('Emulator screenshot %dx%d, center colors %d, mean %.3f' % (report['width'], report['height'], report['colors'], report['mean']))
        if emit_thumbnail:
            emit_thumb(report.pop('thumbnail'))
        return report


def emit_thumb(thumb: bytes) -> None:
    encoded = base64.b64encode(thumb).decode('ascii')
    parts = (len(encoded) + 3499) // 3500
    if parts <= 8:
        for i in range(parts):
            print(f'::notice::VP_EMULATOR_THUMB_{i+1}_OF_{parts}:{encoded[i*3500:(i+1)*3500]}')
    else:
        print('::warning::Emulator thumbnail exceeded annotation limit; see screenshot artifact')


# Explicit allowlist: extract only lifecycle event labels, never the original
# log text, intent, host object, device identifiers or system/app data.
def startup_lifecycle_events(log: str) -> list[str]:
    events = []
    godot = {
        'OnCreate:': 'create', 'OnInitNativeLayer:': 'native_init',
        'Godot native layer setup completed': 'native_setup',
        'OnInitRenderView:': 'render_view', 'OnStart:': 'start',
        'OnResume:': 'resume', 'OnPause:': 'pause', 'OnStop:': 'stop',
        'OnDestroy:': 'destroy', 'OnGodotSetupCompleted': 'setup_complete',
        'OnGodotMainLoopStarted': 'main_loop', 'OnGodotTerminating': 'terminating',
    }
    activity = {
        'Starting intent ': 'activity_create',
        'Reusing existing Godot fragment instance.': 'fragment_reused',
        'Creating new Godot fragment instance.': 'fragment_created',
        'Destroying GodotActivity ': 'activity_destroy',
        'Restarting Godot instance': 'activity_restart',
        'Force quitting Godot instance': 'activity_quit',
        'New launch requested, restarting': 'new_launch_restart',
    }
    for line in log.splitlines():
        match = re.match(r'^[VDIWEF]/(Godot|GodotActivity|GodotRenderer|GodotFragment)\s*\(\s*\d+\):\s*(.*)$', line)
        if not match:
            continue
        tag, message = match.groups()
        if tag == 'Godot' and message.startswith('Godot native layer initialization completed: '):
            value = message.partition(': ')[2].strip()
            if value in ('true', 'false'):
                events.append('native_init_' + value)
            continue
        labels = godot if tag == 'Godot' else activity if tag == 'GodotActivity' else {
            'Destroying Godot Engine': 'render_thread_destroy',
        } if tag == 'GodotRenderer' else {'Engine initialization failed': 'fragment_init_failed'}
        for prefix, label in labels.items():
            if message.startswith(prefix):
                events.append(label)
                break
    return events[-35:]


def report_startup_lifecycle(emu: Emulator) -> None:
    try:
        # Recheck the fixed emulator before reading potentially sensitive logs.
        # Only strict allowlisted event labels, never raw text, are published.
        emu.require_emulator()
        raw = emu.run('logcat', '-d', '-v', 'brief', '-s', 'Godot:V', 'GodotActivity:V',
                      'GodotRenderer:D', 'GodotFragment:E', '*:S', timeout=30)
        events = startup_lifecycle_events(raw)
        print('::notice::Disposable emulator Godot lifecycle labels (last 35): ' + (', '.join(events) or 'none available'))
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        print('::warning::Disposable emulator lifecycle diagnostics unavailable')


def startup_window_events(log: str) -> list[str]:
    # Android event-buffer records can contain intents or other app data.
    # Only keep fixed labels for this exact package/component; never log the
    # record, component suffix, reason string, task ID or intent.
    allowed = {'wm_create_activity', 'wm_destroy_activity', 'wm_relaunch_activity',
               'wm_relaunch_resume_activity', 'wm_pause_activity', 'wm_stop_activity',
               'wm_finish_activity', 'wm_on_create_called', 'wm_on_destroy_called',
               'wm_set_requested_orientation'}
    events = []
    for line in log.splitlines():
        match = re.match(r'^[VDIWEF]/([a-z_]+)\s*\(\s*\d+\):\s*(.*)$', line)
        if not match or match.group(1) not in allowed:
            continue
        message = match.group(2)
        if not re.search(r'(?<![A-Za-z0-9_.])org\.vicepatrol\.mobile/[^,\]\s]+', message):
            continue
        # Categories deliberately contain no free-form reason strings.
        reason = ''
        if re.search(r'config|relaunch', message, re.IGNORECASE):
            reason = ':config_or_relaunch'
        elif re.search(r'finish', message, re.IGNORECASE):
            reason = ':finish'
        label = match.group(1) + reason
        if match.group(1) in ('wm_relaunch_activity', 'wm_relaunch_resume_activity'):
            # AOSP logs the config-change mask as the final hex field. Only
            # include that bounded numeric field, never the original record.
            mask = re.search(r'org\.vicepatrol\.mobile/[^,\]\s]+,\s*(?:0x)?([0-9a-fA-F]{1,8})\s*\]\s*$', message)
            if mask:
                label += ':mask=0x' + mask.group(1).lower()
        events.append(label)
    return events[-35:]


def report_startup_window_events(emu: Emulator) -> None:
    try:
        emu.require_emulator()
        raw = emu.run('logcat', '-b', 'events', '-d', '-v', 'brief', '-t', '10000', timeout=30)
        events = startup_window_events(raw)
        print('::notice::Disposable emulator game window event labels (last 35): ' + (', '.join(events) or 'none available'))
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        print('::warning::Disposable emulator window event diagnostics unavailable')


def enable_startup_diagnostics(emu: Emulator) -> None:
    # Debug tags change only a disposable QEMU emulator, never a phone.
    try:
        emu.require_emulator()
        emu.run('shell', 'setprop', 'log.tag.Godot', 'VERBOSE')
        emu.run('shell', 'setprop', 'log.tag.GodotActivity', 'VERBOSE')
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        print('::warning::Disposable emulator verbose lifecycle logging unavailable')


def record_error_stage(emu: Emulator, stage_file: Path, label: str, previous: int) -> int:
    """Record cumulative Godot errors after a smoke stage without failing it."""
    try:
        log = emu.run('logcat', '-d', '-v', 'brief', '-t', '10000',
                      '-s', 'godot:V', '*:S', timeout=30)
        errors = godot_error_lines(log)
        contexts = godot_error_context(log, limit=max(1, len(errors)))
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        with stage_file.open('a', encoding='utf-8') as handle:
            handle.write(f'STAGE {label}: logcat unavailable\n')
        return previous
    delta = max(0, len(errors) - previous)
    with stage_file.open('a', encoding='utf-8') as handle:
        handle.write(f'STAGE {label}: total={len(errors)} delta={delta}\n')
        # Keep the evidence file bounded even when Godot emits thousands of
        # identical errors. Three context blocks per stage preserve the first
        # changed stage's source without hiding its summary behind a size cap.
        new_contexts = contexts[-delta:] if delta else []
        for context in new_contexts[:3]:
            safe = ''.join(c for c in context if 32 <= ord(c) < 127)
            handle.write(f'ERROR {safe[:600]}\n')
    return len(errors)


def failure_diagnostics(adb: str, screenshot: Path) -> None:
    # Only the fixed, verified disposable emulator is queried. Never use this
    # on a physical device: logcat can contain private data on a real phone.
    try:
        emu = Emulator(adb)
        emu.require_emulator()
        report_startup_lifecycle(emu)
        report_startup_window_events(emu)
        if screenshot.is_file():
            has_thumb = os.environ.get('VP_EMULATOR_EMIT_THUMB') == '1'
            report = summarize_png(screenshot.read_bytes(), thumbnail=has_thumb)
            print('::notice::Last emulator screenshot %dx%d, center colors %d, mean %.3f' % (report['width'], report['height'], report['colors'], report['mean']))
            if has_thumb:
                emit_thumb(report['thumbnail'])
        def diagnostic_log(label: str, *args: str, timeout: int = 40) -> str:
            try:
                return emu.run(*args, timeout=timeout)
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                print(f'::notice::Emulator-only {label} unavailable: {str(exc)[:140]}')
                return ''
        log = diagnostic_log('system log', 'logcat', '-d', '-v', 'brief', '-t', '10000', timeout=40)
        engine = diagnostic_log('engine log', 'logcat', '-d', '-v', 'brief', '-s', 'godot:V', '*:S', timeout=40)
        crash = diagnostic_log('crash log', 'logcat', '-b', 'crash', '-d', '-v', 'brief', '-t', '1000', timeout=40)
        engine_lines = engine.splitlines()
        crash_lines = crash.splitlines()
        engine_errors = godot_error_lines(engine)
        error_context = godot_error_context(engine)
        stage_file = screenshot.parent / 'godot-error-stages.txt'
        stage_lines = []
        try:
            if stage_file.is_file():
                # Read at most the tail 64 KiB. Stage summaries are short and
                # the writer caps per-stage contexts, but an older oversized
                # evidence file must still surface its latest changed stage.
                with stage_file.open('rb') as handle:
                    handle.seek(0, os.SEEK_END)
                    size = handle.tell()
                    handle.seek(max(0, size - 64 * 1024))
                    stage_text = handle.read().decode('utf-8', 'replace')
                stage_lines = [line for line in stage_text.splitlines()
                               if line.startswith('STAGE ') and ' delta=' in line
                               and ' delta=0' not in line]
        except OSError:
            pass
        # The artifact can be unavailable when its storage host is blocked.
        # Surface a few bounded, sanitized error lines as annotations too.
        for line in stage_lines[:3]:
            safe = ''.join(c for c in line if 32 <= ord(c) < 127).replace('%', '%25')[:280]
            print(f'::error::Emulator Godot error stage: {safe}')
        for context in error_context:
            safe = ''.join(c for c in context if 32 <= ord(c) < 127).replace('%', '%25')[:600]
            print(f'::error::Emulator-only Godot runtime error: {safe}')
        groups = {
            # Put the actual error gate first so annotation limits cannot hide
            # it behind less relevant diagnostics. The report is also written
            # to the uploaded emulator evidence directory.
            'Godot errors': engine_errors[-15:],
            'Godot error context': error_context,
            'Godot error stages': stage_lines,
            'Godot first': engine_lines[:15],
            'Godot last': engine_lines[-15:],
            # Tombstones can have hundreds of frames; the beginning contains
            # the signal, abort message, and most useful native backtrace.
            'Crash first': crash_lines[:24],
            'Process death or memory': [line for line in log.splitlines() if ('lowmemorykiller' in line.lower() or 'lmkd' in line.lower() or 'fatal signal' in line.lower() or ('org.vicepatrol.mobile' in line and ('died' in line or 'kill' in line.lower())))][-15:],
        }
        report_lines = []
        for label, lines in groups.items():
            safe = ' | '.join(''.join(c for c in line if 32 <= ord(c) < 127).replace('%', '%25')[:280] for line in lines)
            safe = safe[:6000] or 'no matching entries'
            report_lines.append(f'{label}: {safe}')
            print(f'::notice::Emulator-only {label}: {safe}')
        try:
            (screenshot.parent / 'failure-diagnostics.txt').write_text(
                '\n'.join(report_lines) + '\n', encoding='utf-8')
        except OSError:
            print('::warning::Emulator failure report could not be written')
        try:
            emu.run('shell', 'pidof', PACKAGE)
            print('::notice::Emulator-only game process present at failure diagnostics')
        except RuntimeError:
            print('::notice::Emulator-only game process absent at failure diagnostics')
    except (RuntimeError, OSError, ValueError, zlib.error, subprocess.TimeoutExpired):
        print('::warning::Emulator failure diagnostics unavailable')


def wait_for_game_screen(emu: Emulator, path: Path, *, timeout: float = 150.0) -> dict:
    # A nonuniform splash screen is not the game. Wait for the debug app's
    # post-draw marker, then allow a frame to reach the emulator screenshot.
    deadline = time.monotonic() + timeout
    marker_seen = False
    while True:
        emu.require_running()
        engine = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
        if 'VP_ANDROID_RENDER_READY' in engine:
            marker_seen = True
            time.sleep(3)
            report = emu.screenshot(path)
            emu.require_running()
            if report['width'] > report['height'] and report['colors'] >= 8:
                return report
        if time.monotonic() >= deadline:
            emu.screenshot(path)
            state = 'nonuniform landscape view' if marker_seen else 'Android post-draw readiness marker'
            raise RuntimeError(f'game did not produce {state} before bounded timeout')
        time.sleep(8)


def wait_for_marker(
        emu: Emulator, marker: str, *, timeout: float = 30.0,
        require_focus: bool = True, previous_count: int = 0) -> None:
    deadline = time.monotonic() + timeout
    while True:
        if require_focus:
            emu.require_running()
        log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
        if log.count(marker) > previous_count:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f'Android input marker {marker} not observed before timeout')
        time.sleep(2)


def marker_count(emu: Emulator, marker: str) -> int:
    return emu.run(
        'logcat', '-d', '-s', 'godot:I', '*:S', timeout=30).count(marker)


def require_paused_view(before: dict, paused: dict) -> None:
    if (before['width'], before['height']) != (paused['width'], paused['height']):
        raise RuntimeError('pause changed the viewport dimensions')
    if paused['mean'] >= before['mean'] * 0.7:
        raise RuntimeError(
            f'pause did not produce the expected darker overlay '
            f'(before mean {before["mean"]:.3f}, paused mean {paused["mean"]:.3f})')


def require_resumed_view(before: dict, resumed: dict) -> None:
    if (before['width'], before['height']) != (resumed['width'], resumed['height']) or abs(before['mean'] - resumed['mean']) > 0.12:
        raise RuntimeError('resume did not restore the expected game view')


def find_multitouch_devices(events: str) -> list[dict]:
    # Parse only emulator-reported Linux input capability metadata. A device
    # needs protocol-B slots, tracking IDs and both coordinate axes.
    found = []
    for block in re.split(r'(?=add device \d+: )', events):
        path = re.search(r'^add device \d+: (/dev/input/event\d+)\s*$', block, re.MULTILINE)
        if not path or not all(key in block for key in ('ABS_MT_SLOT', 'ABS_MT_TRACKING_ID', 'ABS_MT_POSITION_X', 'ABS_MT_POSITION_Y')):
            continue
        ranges = {}
        for axis in ('ABS_MT_SLOT', 'ABS_MT_POSITION_X', 'ABS_MT_POSITION_Y'):
            match = re.search(rf'{axis}\s*:\s*value\s*-?\d+\s*,\s*min\s*(-?\d+)\s*,\s*max\s*(-?\d+)', block)
            if match:
                ranges[axis] = [int(match.group(1)), int(match.group(2))]
        if len(ranges) == 3 and all(bounds[1] > bounds[0] for bounds in ranges.values()):
            # Device names are metadata, not trusted CI workflow commands.
            # Restrict characters and length before printing any annotation.
            name_match = re.search(r'^\s*name:\s*"([^"\r\n]*)"', block, re.MULTILINE)
            raw_name = name_match.group(1) if name_match else ''
            name = re.sub(r'[^a-zA-Z0-9 ._-]', '_', raw_name)[:64] or 'unknown'
            found.append({'path': path.group(1), 'name': name, 'ranges': ranges})
    return found


def find_touch_viewports(dump: str, devices: list[dict]) -> list[dict]:
    # Only read InputReader's own mapper metadata for already-discovered,
    # safely named candidates. Never emit the raw dump: it may contain other
    # device descriptors, system state, or account-sensitive data.
    start = dump.find('Input Reader State')
    if start < 0:
        return []
    dump = dump[start:]
    end_reader = re.search(r'^[ \t]*NextTimeout:', dump, re.MULTILINE)
    if end_reader:
        dump = dump[:end_reader.start()]
    headers = list(re.finditer(r'^[ \t]*Device \d+: ([^\r\n]+)$', dump, re.MULTILINE))
    names = {d['name'] for d in devices if d['name'] != 'unknown'}
    matches = []
    for index, header in enumerate(headers):
        name = header.group(1).strip()
        if name not in names:
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(dump)
        block = dump[header.end():end]
        if not re.search(r'^[ \t]*Touch Input Mapper \(mode - [A-Za-z_]+\):', block, re.MULTILINE):
            continue
        viewport = re.search(r'^[ \t]*Viewport [A-Z_]+: displayId=(-?\d{1,10}),[^\r\n]*?orientation=(-?\d{1,3}),[^\r\n]*?isActive=\[([01])\]', block, re.MULTILINE)
        if viewport:
            observation = {'name': name, 'display_id': int(viewport.group(1)),
                           'orientation': int(viewport.group(2)), 'active': viewport.group(3) == '1'}
            # Android dumps this affine matrix at four decimal places. It is
            # diagnostic only: rounding makes it unsuitable for precise input.
            number = r'(-?\d{1,6}\.\d{4})'
            row = r'[ \t]+' + r'[ \t]+'.join([number] * 3) + r'[ \t]*\r?\n'
            transform = re.search(r'^[ \t]*RawToDisplay Transform:[^\r\n]*\r?\n' + row * 3, block, re.MULTILINE)
            if transform:
                values = [float(value) for value in transform.groups()]
                observation['rounded_transform'] = [values[i:i+3] for i in range(0, 9, 3)]
            matches.append(observation)
    return matches


def probe_emulator_multitouch(emu: Emulator) -> None:
    # Read capability metadata only; this does not inject multi-finger input.
    # Target/property check is repeated after adb root restarts the server.
    try:
        emu.require_emulator()
        emu.run('root', timeout=45)
        emu.run('wait-for-device', timeout=60)
        emu.require_emulator()
        if emu.run('shell', 'id', '-u') != '0':
            print('::notice::Disposable emulator input probe: adb root unavailable')
            return
        devices = find_multitouch_devices(emu.run('shell', 'getevent', '-lp', timeout=45))
        # CI limits annotations per step. Summarize rather than consume one
        # per device, or later viewport results can disappear from the UI.
        candidates = '; '.join(
            f"{d['path']} {d['name']} slot={d['ranges']['ABS_MT_SLOT']} x={d['ranges']['ABS_MT_POSITION_X']} y={d['ranges']['ABS_MT_POSITION_Y']}"
            for d in devices[:16])
        print(f'::notice::Disposable emulator protocol-B candidates ({len(devices)}, up to 16 shown): {candidates or "none"}')
        # Observe only InputReader's display metadata; no event injection.
        mappings = find_touch_viewports(emu.run('shell', 'dumpsys', 'input', timeout=45), devices)
        viewports = '; '.join(
            f"{m['name']} display={m['display_id']} orientation={m['orientation']} active={m['active']}"
            for m in mappings[:16])
        print(f'::notice::InputReader touch viewport observations ({len(mappings)}, up to 16 shown; not input-delivery proof): {viewports or "none"}')
        active_transforms = '; '.join(
            f"{m['name']} rounded={m.get('rounded_transform', 'unavailable')}"
            for m in [item for item in mappings if item['active'] and item['display_id'] == 0][:16])
        print(f'::notice::Active display 0 raw-to-display matrix (rounded diagnostic only): {active_transforms or "unavailable"}')
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        print('::warning::Disposable emulator input capability probe was unavailable')


def exercise_emulator_multitouch(emu: Emulator, dex: Path) -> None:
    # Framework-injected pointer stream, not raw device events or a phone test.
    # The host and the Java process both refuse non-QEMU targets. A fixed path
    # and fixed serial avoid arbitrary device/shell arguments.
    if not dex.is_file() or dex.stat().st_size == 0:
        raise RuntimeError('CI multitouch injector DEX missing')
    emu.require_emulator()
    emu.require_running()
    markers = ('VP_ANDROID_MULTI_TOUCH_LOOK_MOVE_RUN', 'VP_ANDROID_MULTI_TOUCH_AFTER_RUN_RELEASE',
               'VP_ANDROID_MULTI_TOUCH_AFTER_LOOK_RELEASE', 'VP_ANDROID_MULTI_TOUCH_ALL_RELEASED',
               'VP_ANDROID_PAUSE_HELD_CONTROLS_CLEARED', 'VP_ANDROID_PAUSE_STALE_DRAGS_IGNORED')
    old_log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
    if any(marker in old_log for marker in markers):
        raise RuntimeError('multi-touch marker was present before injection')
    remote = '/data/local/tmp/vice-patrol-ci-multitouch.dex'
    try:
        emu.run('push', str(dex), remote, timeout=30)
        emu.require_emulator()
        emu.require_running()
        result = emu.run('shell', 'env', f'CLASSPATH={remote}', 'app_process', '/system/bin',
                         'VicePatrolMultitouch', timeout=45)
        if 'VP_MULTI_TOUCH_INJECTION_COMPLETE' not in result.splitlines():
            error = re.search(r'\bVP_MULTI_TOUCH_FAILURE_[A-Za-z0-9_]{1,64}\b', result)
            raise RuntimeError('multi-touch injector did not complete' + (': ' + error.group(0) if error else ''))
        for marker in markers:
            wait_for_marker(emu, marker, timeout=30)
        emu.require_running()
        print('::notice::Emulator framework-injected multi-touch release and pause/resume stale-drag checks passed (not physical touchscreen evidence).')
    finally:
        try:
            emu.require_emulator()
            emu.run('shell', 'rm', '-f', remote, timeout=15)
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            print('::warning::Could not remove emulator-only input injector')


def is_expected_smoke_settings(contents: str) -> bool:
    # This parses a CI-owned disposable emulator file and never echoes it.
    if len(contents) > 4096:
        return False
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    try:
        parser.read_string(contents)
        return parser.get('controls', 'look_level', fallback='') == '4' and parser.get('controls', 'invert_vertical', fallback='') == 'true'
    except configparser.Error:
        return False


def wait_for_fresh_render(emu: Emulator, previous_count: int, *, timeout: float = 90.0) -> None:
    deadline = time.monotonic() + timeout
    while True:
        emu.require_running()
        log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
        if log.count('VP_ANDROID_RENDER_READY') > previous_count:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('fresh Android render marker not observed after restart')
        time.sleep(2)


def exercise_emulator_settings_restart(emu: Emulator, output: Path) -> None:
    # QEMU-only: this force-stops the game and reads this test app's settings.
    # Never read an arbitrary device's private files or print the file contents.
    emu.require_emulator()
    emu.require_running()
    log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
    if 'VP_ANDROID_SETTINGS_RELOADED' in log:
        raise RuntimeError('settings reload marker existed before settings test')
    old_render_count = log.count('VP_ANDROID_RENDER_READY')
    if old_render_count < 1:
        raise RuntimeError('initial render marker missing before settings test')
    old_pid = emu.run('shell', 'pidof', PACKAGE)
    # Fixed 1280x720 emulator UI. Values are checked from the debug app's own
    # private file; a wrong tap cannot silently pass as a settings test.
    emu.run('shell', 'input', 'touchscreen', 'tap', '1195', '47')
    time.sleep(2)
    emu.require_running()
    emu.run('shell', 'input', 'touchscreen', 'tap', '768', '266')
    emu.run('shell', 'input', 'touchscreen', 'tap', '640', '332')
    time.sleep(1)
    emu.require_emulator()
    contents = emu.run('shell', 'run-as', PACKAGE, 'cat', 'files/controls.cfg')
    if not is_expected_smoke_settings(contents):
        raise RuntimeError('emulator UI did not persist expected smoke settings')
    emu.require_emulator()
    emu.require_running()
    emu.run('shell', 'am', 'force-stop', PACKAGE)
    launch = emu.run('shell', 'am', 'start', '-W', '-a', 'android.intent.action.MAIN',
                     '-c', 'android.intent.category.LAUNCHER', '-p', PACKAGE, timeout=120)
    if 'Error' in launch or 'Status: ok' not in launch:
        raise RuntimeError('settings restart launch did not report success')
    wait_for_marker(emu, 'VP_ANDROID_SETTINGS_RELOADED', timeout=90)
    wait_for_fresh_render(emu, old_render_count)
    if emu.run('shell', 'pidof', PACKAGE) == old_pid:
        raise RuntimeError('settings restart did not create a new game process')
    time.sleep(3)
    report = emu.screenshot(output / '10-settings-restart.png')
    if report['width'] <= report['height'] or report['colors'] < 8:
        raise RuntimeError('settings restart did not render a nonuniform landscape scene')
    emu.require_running()
    print('::notice::Disposable emulator settings saved and reloaded after a new game process (not a phone test).')


def wait_for_emulator_game(emu: Emulator, timeout: int = 60) -> None:
    # Enabling a display overlay or changing configuration can recreate the
    # activity. Poll through transient process/focus absence instead of
    # treating a mid-relaunch snapshot as a game crash.
    deadline = time.monotonic() + timeout
    last_state = ''
    while True:
        try:
            emu.require_running()
            if last_state:
                print('::notice::Emulator game became focused after a configuration relaunch.')
            return
        except RuntimeError as exc:
            state = str(exc)[:140]
            if state != last_state:
                print(f'::notice::Waiting for emulator game: {state}')
                last_state = state
            if time.monotonic() >= deadline:
                raise
            time.sleep(2)


def relaunch_emulator_game(emu: Emulator) -> None:
    # Runtime RRO changes can recreate the activity through Android's
    # configuration path, which has been flaky on this QEMU image. Start a
    # fresh process so the cutout check measures rendering under the overlay,
    # not that unrelated relaunch path.
    emu.require_emulator()
    log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
    old_render_count = log.count('VP_ANDROID_RENDER_READY')
    emu.require_emulator()
    emu.run('shell', 'am', 'force-stop', PACKAGE)
    emu.require_emulator()
    launch = emu.run('shell', 'am', 'start', '-W', '-a', 'android.intent.action.MAIN',
                     '-c', 'android.intent.category.LAUNCHER', '-p', PACKAGE, timeout=120)
    if 'Error' in launch or 'Status: ok' not in launch:
        raise RuntimeError('cutout verification launch did not report success')
    wait_for_emulator_game(emu)
    wait_for_fresh_render(emu, old_render_count)


def exercise_emulator_landscape_rotation(
        emu: Emulator,
        output: Path,
        *,
        prefix: str = '11-landscape-rotation',
        restored_name: str = '12-landscape-restored',
        touch_check: bool = False,
) -> None:
    # Rotate only the fixed disposable emulator, then restore its prior system
    # settings in a finally block. The game must remain usable under both
    # Android landscape rotation requests; this is not a phone orientation test.
    emu.require_emulator()
    emu.require_running()
    original_accel = emu.run('shell', 'settings', 'get', 'system', 'accelerometer_rotation')
    original_user = emu.run('shell', 'settings', 'get', 'system', 'user_rotation')
    if original_accel not in ('0', '1') or original_user not in ('0', '1', '2', '3'):
        raise RuntimeError('emulator rotation settings were not in the expected bounded format')
    settings_may_have_changed = False
    paused_baseline = None
    paused_for_cleanup = False
    try:
        emu.require_emulator()
        settings_may_have_changed = True
        emu.run('shell', 'settings', 'put', 'system', 'accelerometer_rotation', '0')
        if emu.run('shell', 'settings', 'get', 'system', 'accelerometer_rotation') != '0':
            raise RuntimeError('emulator did not lock sensor rotation for the test')
        for user_rotation, degrees in ((1, 90), (3, 270)):
            emu.require_emulator()
            emu.run('shell', 'settings', 'put', 'system', 'user_rotation', str(user_rotation))
            if emu.run('shell', 'settings', 'get', 'system', 'user_rotation') != str(user_rotation):
                raise RuntimeError('emulator did not accept the requested landscape rotation')
            # Let WindowManager apply the setting and Godot process the resize.
            time.sleep(3)
            wait_for_emulator_game(emu)
            report = emu.screenshot(output / f'{prefix}-{degrees}.png')
            if report['width'] <= report['height'] or report['colors'] < 8:
                raise RuntimeError(f'game did not render a nonuniform landscape scene at requested rotation {degrees}')
            emu.require_running()
            if touch_check:
                touch_baseline = exercise_emulator_rotation_touch(
                    emu, output, degrees, report)
                paused_baseline = exercise_emulator_rotation_lifecycle(
                    emu, output, degrees, touch_baseline)
        if touch_check:
            # Repeat both orientations while paused. The paused UI must stay
            # visible and the game must not silently resume.
            pause_emulator_game(
                emu, output, f'{prefix}-paused-start.png', paused_baseline)
            paused_for_cleanup = True
            for user_rotation, degrees in ((1, 90), (3, 270)):
                emu.require_emulator()
                emu.run('shell', 'settings', 'put', 'system', 'user_rotation', str(user_rotation))
                if emu.run('shell', 'settings', 'get', 'system', 'user_rotation') != str(user_rotation):
                    raise RuntimeError('emulator did not accept the paused landscape rotation')
                time.sleep(3)
                wait_for_emulator_game(emu)
                paused = emu.screenshot(output / f'{prefix}-paused-{degrees}.png')
                require_paused_view(paused_baseline, paused)
                emu.require_running()
                exercise_emulator_paused_lifecycle(
                    emu, output, degrees, paused_baseline)
    finally:
        if settings_may_have_changed:
            # A guard failure on restoration must fail loudly; never issue
            # further settings writes to a target no longer identified as QEMU.
            emu.require_emulator()
            emu.run('shell', 'settings', 'put', 'system', 'accelerometer_rotation', '0')
            emu.run('shell', 'settings', 'put', 'system', 'user_rotation', original_user)
            emu.run('shell', 'settings', 'put', 'system', 'accelerometer_rotation', original_accel)
            emu.require_emulator()
            if (emu.run('shell', 'settings', 'get', 'system', 'accelerometer_rotation') != original_accel
                    or emu.run('shell', 'settings', 'get', 'system', 'user_rotation') != original_user):
                raise RuntimeError('emulator rotation settings were not restored')
    if paused_for_cleanup:
        wait_for_emulator_game(emu)
        resume_emulator_game(
            emu, output, f'{restored_name}-resumed.png', paused_baseline)
    time.sleep(2)
    wait_for_emulator_game(emu)
    restored = emu.screenshot(output / f'{restored_name}.png')
    if restored['width'] <= restored['height'] or restored['colors'] < 8:
        raise RuntimeError('game did not render after restoring emulator orientation settings')
    emu.require_running()
    if touch_check:
        print('::notice::Disposable emulator rendered and completed pause/resume touch plus active/paused HOME/foreground lifecycle checks at both landscape rotations, including rotating while paused; original rotation settings restored (not a phone test).')
    else:
        print('::notice::Disposable emulator rendered under both landscape rotation settings; original rotation settings restored (not a phone test).')


SAFE_AREA_MARKER = 'VP_ANDROID_SAFE_AREA'
SAFE_AREA_PATTERN = re.compile(
    r'\b' + re.escape(SAFE_AREA_MARKER) + r' (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5})(?![\d-])')


def parse_safe_area_markers(log: str) -> list[tuple[int, int, int, int]]:
    # Parse only the debug build's bounded canvas-geometry marker. Never
    # forward the log line itself into an annotation.
    areas = []
    for line in log.splitlines():
        match = SAFE_AREA_PATTERN.search(line)
        if match:
            areas.append(tuple(int(value) for value in match.groups()))
    return areas


def read_safe_area_markers(emu: Emulator) -> list[tuple[int, int, int, int]]:
    return parse_safe_area_markers(
        emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30))


def wait_for_safe_area_marker(
        emu: Emulator, previous_count: int,
        *, timeout: float = 60.0) -> tuple[tuple[int, int, int, int], int]:
    deadline = time.monotonic() + timeout
    while True:
        emu.require_running()
        areas = read_safe_area_markers(emu)
        if len(areas) > previous_count:
            # The app rechecks safe areas on a 0.5 s timer. Let a delayed
            # inset update arrive instead of accepting the first frame's
            # potentially stale geometry.
            time.sleep(2)
            emu.require_running()
            settled = read_safe_area_markers(emu)
            if settled:
                return settled[-1], len(settled)
            return areas[-1], len(areas)
        if time.monotonic() >= deadline:
            raise RuntimeError('fresh Android safe-area marker not observed')
        time.sleep(2)


def require_valid_safe_area(
        area: tuple[int, int, int, int], width: int, height: int,
        label: str) -> None:
    x, y, w, h = area
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        raise RuntimeError(f'{label} safe area was outside the rendered landscape viewport')


def pause_button_center(area: tuple[int, int, int, int]) -> tuple[int, int]:
    # Mirror PauseUI.apply_safe_layout for the fixed 130x54 pause button.
    x, y, width, height = area
    margin_x = min(20.0, width / 8.0)
    margin_y = min(20.0, height / 8.0)
    available_x = max(0.0, width - margin_x * 2.0)
    available_y = max(0.0, height - margin_y * 2.0)
    scale = min(1.0, available_x / 130.0, available_y / 54.0)
    if scale <= 0.0:
        raise RuntimeError('safe area leaves no room for the pause button')
    drawn_width, drawn_height = 130.0 * scale, 54.0 * scale
    return (round(x + width - margin_x - drawn_width / 2.0),
            round(y + margin_y + drawn_height / 2.0))


PAUSE_LAYOUT_MARKER = 'VP_ANDROID_PAUSE_LAYOUT'
PAUSE_LAYOUT_PATTERN = re.compile(
    r'\b' + re.escape(PAUSE_LAYOUT_MARKER) +
    r' MONITOR (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5})' +
    r' RESUME (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5}) (-?\d{1,5})(?![\d-])')


def parse_pause_layout_markers(
        log: str) -> list[tuple[tuple[int, int, int, int], tuple[int, int, int, int]]]:
    layouts = []
    for match in PAUSE_LAYOUT_PATTERN.finditer(log):
        values = tuple(int(value) for value in match.groups())
        layouts.append((values[:4], values[4:]))
    return layouts


def read_pause_layout_markers(
        emu: Emulator) -> list[tuple[tuple[int, int, int, int], tuple[int, int, int, int]]]:
    return parse_pause_layout_markers(
        emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30))


def wait_for_pause_layout_marker(
        emu: Emulator, previous_count: int = 0,
        timeout: float = 30.0) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    deadline = time.monotonic() + timeout
    while True:
        emu.require_running()
        layouts = read_pause_layout_markers(emu)
        if len(layouts) > previous_count:
            return layouts[-1]
        if time.monotonic() >= deadline:
            raise RuntimeError('Android pause-layout marker not observed before timeout')
        time.sleep(2)


def tap_layout_center(
        emu: Emulator, rect: tuple[int, int, int, int], label: str) -> None:
    x, y, width, height = rect
    if width <= 0 or height <= 0:
        raise RuntimeError(f'{label} has no tappable area')
    emu.run('shell', 'input', 'touchscreen', 'tap',
            str(round(x + width / 2.0)), str(round(y + height / 2.0)))


def probe_emulator_system_ui_interruption(
        emu: Emulator, output: Path) -> bool:
    # Approximate a system-UI interruption while a touch is active. This is
    # not a physical notification, gesture-navigation or phone-lifecycle test.
    emu.require_emulator()
    emu.require_running()
    original_pid = emu.run('shell', 'pidof', PACKAGE)
    if not original_pid:
        raise RuntimeError('game process missing before system UI interruption')
    # Capture the pause baseline before movement can point the camera at a
    # dark wall, which would make an already-dark scene look like the overlay.
    before = emu.screenshot(output / '12f-system-ui-before.png')
    if before['width'] <= before['height'] or before['colors'] < 8:
        raise RuntimeError('system UI interruption did not start from landscape gameplay')
    swipe = subprocess.Popen(
        [emu.adb, '-s', SERIAL, 'shell', 'input', 'touchscreen', 'swipe',
         '160', '560', '160', '380', '20000'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shade_expanded = False
    try:
        time.sleep(2)
        if swipe.poll() is not None:
            raise RuntimeError('movement swipe ended before system UI interruption')
        emu.require_emulator()
        shade_expanded = True
        emu.run('shell', 'cmd', 'statusbar', 'expand-notifications')
        time.sleep(2)
        emu.run('shell', 'cmd', 'statusbar', 'collapse')
        shade_expanded = False
        if swipe.wait(timeout=25) != 0:
            raise RuntimeError('movement swipe injection failed during system UI interruption')
        emu.require_running()
        if emu.run('shell', 'pidof', PACKAGE) != original_pid:
            raise RuntimeError('system UI interruption restarted the game process')
        paused = emu.screenshot(output / '12g-system-ui-paused.png')
        if (before['width'], before['height']) != (paused['width'], paused['height']):
            raise RuntimeError('system UI interruption changed viewport dimensions')
        if paused['mean'] >= before['mean'] * 0.7:
            print('::warning::Notification shade did not auto-pause the game on this emulator; touch-interruption assertion skipped (not a phone test).')
            return False
        emu.run('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        time.sleep(2)
        emu.require_running()
        resumed = emu.screenshot(output / '12h-system-ui-resumed.png')
        # The camera may have moved while the swipe was active. Verify the
        # darker pause overlay disappeared, not an exact scene mean.
        require_paused_view(resumed, paused)
        print('::notice::Disposable emulator returned from notification-shade interruption with the same process, auto-paused game and restored gameplay (not a phone test).')
        return True
    finally:
        if shade_expanded:
            try:
                emu.run('shell', 'cmd', 'statusbar', 'collapse')
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                print('::warning::Disposable emulator notification shade could not be collapsed')
        if swipe.poll() is None:
            swipe.terminate()
            try:
                swipe.wait(timeout=5)
            except subprocess.TimeoutExpired:
                swipe.kill()
                swipe.wait()


def exercise_emulator_frame_monitor(emu: Emulator, output: Path) -> None:
    # Functional debug-UI check only. Emulator frame intervals are not a
    # physical-device frame-pacing measurement.
    emu.require_emulator()
    emu.require_running()
    before = emu.screenshot(output / '12a-frame-monitor-before.png')
    if before['width'] <= before['height'] or before['colors'] < 8:
        raise RuntimeError('frame monitor check did not start from landscape gameplay')
    layouts = read_pause_layout_markers(emu)
    if layouts:
        monitor_rect, resume_rect = layouts[-1]
    else:
        monitor_rect, resume_rect = wait_for_pause_layout_marker(emu)
    require_valid_safe_area(
        monitor_rect, before['width'], before['height'], 'frame-monitor toggle')
    require_valid_safe_area(
        resume_rect, before['width'], before['height'], 'pause resume button')
    enabled_before = marker_count(emu, 'VP_ANDROID_FRAME_MONITOR_ENABLED')
    ready_before = marker_count(emu, 'VP_ANDROID_FRAME_MONITOR_READY')
    pause_emulator_game(
        emu, output, '12a-frame-monitor-paused-start', before)
    tap_layout_center(emu, monitor_rect, 'frame-monitor toggle')
    wait_for_marker(
        emu, 'VP_ANDROID_FRAME_MONITOR_ENABLED',
        previous_count=enabled_before)
    resume_emulator_game(
        emu, output, '12b-frame-monitor-resumed', before)
    wait_for_marker(
        emu, 'VP_ANDROID_FRAME_MONITOR_READY', previous_count=ready_before)
    time.sleep(1)
    report = emu.screenshot(output / '12c-frame-monitor.png')
    require_resumed_view(before, report)
    emu.require_running()
    pause_emulator_game(
        emu, output, '12d-frame-monitor-paused', before)
    layouts = read_pause_layout_markers(emu)
    if layouts:
        monitor_rect, _ = layouts[-1]
    disabled_before = marker_count(emu, 'VP_ANDROID_FRAME_MONITOR_DISABLED')
    tap_layout_center(emu, monitor_rect, 'frame-monitor toggle')
    wait_for_marker(
        emu, 'VP_ANDROID_FRAME_MONITOR_DISABLED',
        previous_count=disabled_before)
    resume_emulator_game(
        emu, output, '12e-frame-monitor-disabled', before)
    print('::notice::Disposable emulator toggled the debug frame monitor through the pause UI and observed sampled frames (not a frame-pacing test).')


def pause_emulator_game(
        emu: Emulator, output: Path, name: str, before: dict) -> dict:
    # Exercise the actual top-right pause target. Coordinates come from the
    # app-reported safe area, not an assumed cutout layout.
    areas = read_safe_area_markers(emu)
    area = areas[-1] if areas else (0, 0, 1280, 720)
    require_valid_safe_area(area, before['width'], before['height'], 'rotation-touch')
    tap_x, tap_y = pause_button_center(area)
    emu.require_running()
    emu.run('shell', 'input', 'touchscreen', 'tap', str(tap_x), str(tap_y))
    time.sleep(2)
    emu.require_running()
    paused = emu.screenshot(output / f'{name}.png')
    require_paused_view(before, paused)
    return paused


def resume_emulator_game(
        emu: Emulator, output: Path, name: str, before: dict) -> dict:
    emu.run('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    time.sleep(2)
    emu.require_running()
    resumed = emu.screenshot(output / f'{name}.png')
    require_resumed_view(before, resumed)
    return resumed


def exercise_emulator_rotation_touch(
        emu: Emulator, output: Path, degrees: int,
        before: dict) -> dict:
    pause_emulator_game(
        emu, output, f'rotation-{degrees}-paused', before)
    return resume_emulator_game(
        emu, output, f'rotation-{degrees}-resumed', before)


def background_and_foreground_emulator_game(emu: Emulator) -> None:
    # Verify the same Android process survives HOME and a launcher return.
    emu.require_emulator()
    emu.require_running()
    original_pid = emu.run('shell', 'pidof', PACKAGE)
    if not original_pid:
        raise RuntimeError('game process missing before lifecycle check')
    emu.run('shell', 'input', 'keyevent', 'KEYCODE_HOME')
    time.sleep(2)
    if emu.run('shell', 'pidof', PACKAGE) != original_pid:
        raise RuntimeError('game process did not survive emulator backgrounding')
    foreground = emu.run(
        'shell', 'am', 'start', '-W',
        '-a', 'android.intent.action.MAIN',
        '-c', 'android.intent.category.LAUNCHER',
        '-p', PACKAGE, timeout=120)
    if 'Error' in foreground or 'Status: ok' not in foreground:
        raise RuntimeError('game foreground return did not report success')
    time.sleep(3)
    emu.require_running()
    if emu.run('shell', 'pidof', PACKAGE) != original_pid:
        raise RuntimeError('lifecycle check restarted the game process')


def exercise_emulator_rotation_lifecycle(
        emu: Emulator, output: Path, degrees: int,
        before: dict) -> dict:
    # Verify Android background/foreground at each requested orientation. The
    # game intentionally auto-pauses on focus loss and stays paused on return;
    # this check does not assume it silently resumes gameplay.
    background_and_foreground_emulator_game(emu)
    paused = emu.screenshot(output / f'rotation-{degrees}-background-paused.png')
    require_paused_view(before, paused)
    return resume_emulator_game(
        emu, output, f'rotation-{degrees}-foreground-resumed', before)


def exercise_emulator_paused_lifecycle(
        emu: Emulator, output: Path, degrees: int,
        paused_before: dict) -> dict:
    # Backgrounding an already-paused game must not resume it on return.
    background_and_foreground_emulator_game(emu)
    paused = emu.screenshot(
        output / f'rotation-paused-{degrees}-background.png')
    require_paused_view(paused_before, paused)
    return paused


CUTOUT_OVERLAY_PREFIX = 'com.android.internal.display.cutout.emulation.'
CUTOUT_OVERLAY_PATTERN = re.compile(
    r'^\[([ xX])\]\s+(' + re.escape(CUTOUT_OVERLAY_PREFIX) + r'[a-z0-9_]+)$')


def parse_emulator_cutout_overlays(listing: str) -> dict[str, bool]:
    # `cmd overlay list` is system state, not app data. Only retain strict
    # emulation package names and enabled bits; never echo the raw listing.
    overlays = {}
    for line in listing.splitlines():
        match = CUTOUT_OVERLAY_PATTERN.fullmatch(line.strip())
        if match:
            overlays[match.group(2)] = match.group(1).lower() == 'x'
    return overlays


def read_emulator_cutout_overlays(emu: Emulator) -> dict[str, bool]:
    return parse_emulator_cutout_overlays(
        emu.run('shell', 'cmd', 'overlay', 'list', timeout=30))


def choose_cutout_emulation(overlays: dict[str, bool]) -> str:
    for suffix in ('corner', 'hole', 'tall', 'double', 'waterfall'):
        candidate = CUTOUT_OVERLAY_PREFIX + suffix
        if candidate in overlays:
            return candidate
    return min(overlays)


def restore_emulator_cutout_overlays(
        emu: Emulator, original: dict[str, bool], target: str) -> None:
    # Restore only this emulation category. A guard failure must be loud and
    # must not lead to writes to a target no longer identified as QEMU.
    emu.require_emulator()
    originally_enabled = sorted(package for package, enabled in original.items() if enabled)
    if originally_enabled:
        emu.run('shell', 'cmd', 'overlay', 'enable-exclusive', '--category',
                originally_enabled[0])
    else:
        emu.run('shell', 'cmd', 'overlay', 'disable', target)
    emu.require_emulator()
    if read_emulator_cutout_overlays(emu) != original:
        raise RuntimeError('emulator cutout overlay state was not restored')


def exercise_emulator_cutout_insets(emu: Emulator, output: Path) -> bool:
    # Probe for AOSP's emulator cutout RROs and only claim a check when the
    # app-reported safe area actually changes. Some emulator images accept the
    # overlay but never expose a cutout to apps; those runs must skip rather
    # than presenting ordinary rendering as inset coverage.
    emu.require_emulator()
    emu.require_running()
    try:
        original = read_emulator_cutout_overlays(emu)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        print('::warning::Disposable emulator cutout overlay probe unavailable; simulated cutout check skipped (not a phone test).')
        return False
    if not original:
        print('::warning::Disposable emulator image exposes no recognized cutout emulation overlay; simulated cutout check skipped (not a phone test).')
        return False
    target = choose_cutout_emulation(original)
    baseline_areas = read_safe_area_markers(emu)
    if baseline_areas:
        baseline_area = baseline_areas[-1]
    else:
        baseline_area, _ = wait_for_safe_area_marker(emu, 0)
    emu.require_emulator()
    mutation_attempted = False
    pre_restore_count = 0
    cutout_area = baseline_area
    cutout_effective = False
    try:
        # Count only markers produced after this point, so an earlier resume
        # or rotation cannot masquerade as the cutout/restored measurement.
        pre_cutout_count = len(read_safe_area_markers(emu))
        mutation_attempted = True
        emu.run('shell', 'cmd', 'overlay', 'enable-exclusive', '--category', target)
        emu.require_emulator()
        if not read_emulator_cutout_overlays(emu).get(target, False):
            raise RuntimeError('emulator did not enable the simulated display cutout')
        relaunch_emulator_game(emu)
        cutout_area, _ = wait_for_safe_area_marker(emu, pre_cutout_count)
        if cutout_area != baseline_area:
            cutout_effective = True
            report = emu.screenshot(output / '13-cutout.png')
            if report['width'] <= report['height'] or report['colors'] < 8:
                raise RuntimeError('game did not render a nonuniform landscape scene under simulated cutout')
            require_valid_safe_area(baseline_area, report['width'], report['height'], 'baseline')
            require_valid_safe_area(cutout_area, report['width'], report['height'], 'simulated-cutout')
            emu.require_running()
            exercise_emulator_landscape_rotation(
                emu, output, prefix='14-cutout-rotation',
                restored_name='15-cutout-landscape-restored')
        pre_restore_count = len(read_safe_area_markers(emu))
    finally:
        if mutation_attempted:
            restore_emulator_cutout_overlays(emu, original, target)
    relaunch_emulator_game(emu)
    if not cutout_effective:
        print('::warning::Simulated cutout overlay was enabled but the app-reported safe area stayed %s; this emulator image did not expose a usable cutout inset check. Skipped (not a phone test).' % (baseline_area,))
        return False
    restored_area, _ = wait_for_safe_area_marker(emu, pre_restore_count)
    restored = emu.screenshot(output / '16-cutout-restored.png')
    if restored['width'] <= restored['height'] or restored['colors'] < 8:
        raise RuntimeError('game did not render after restoring emulator cutout overlays')
    require_valid_safe_area(restored_area, restored['width'], restored['height'], 'restored')
    if restored_area != baseline_area:
        raise RuntimeError('game safe area did not return to baseline after cutout restoration')
    emu.require_running()
    print('::notice::Disposable emulator cutout safe area changed from %s to %s and restored at both landscape rotations; original overlay state restored (not a phone test).' % (baseline_area, cutout_area))
    return True


def settle_seconds(value: str) -> int:
    try:
        seconds = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('settle time must be an integer') from exc
    if not 0 <= seconds <= 30:
        raise argparse.ArgumentTypeError('settle time must be between 0 and 30 seconds')
    return seconds


def wait_after_emulator_install(emu: Emulator, seconds: int) -> None:
    # A CI-only experiment, not a solution to Android activity recreation.
    # Recheck the fixed QEMU target before doing anything to the emulator.
    if not isinstance(seconds, int) or not 0 <= seconds <= 30:
        raise ValueError('invalid emulator install settle time')
    if seconds:
        emu.require_emulator()
        print(f'::notice::Disposable emulator install settling experiment: wait {seconds} seconds; this does not prove startup reliability.')
        time.sleep(seconds)


def run_smoke(adb: str, apk: Path, output: Path, multitouch_dex: Path | None = None, install_settle_seconds: int = 0) -> None:
    if not apk.is_file() or apk.stat().st_size == 0:
        raise RuntimeError('debug APK missing')
    emu = Emulator(adb)
    # Fixed target + emulator property guard before any modifying ADB command.
    emu.require_emulator()
    # The stock emulator's first full-screen launch shows an Android-owned
    # ImmersiveModeConfirmation window. Pre-confirm it on this disposable
    # emulator so it cannot obscure the game; this does not test phone UX.
    emu.run('shell', 'settings', 'put', 'secure', 'immersive_mode_confirmations', 'confirmed')
    if emu.run('shell', 'settings', 'get', 'secure', 'immersive_mode_confirmations') != 'confirmed':
        raise RuntimeError('could not suppress emulator immersive-mode confirmation')
    # Reduce software rendering cost on the CI-only emulator. Logs are cleared
    # only after verifying the fixed emulator target; never clear a phone's logs.
    emu.run('shell', 'wm', 'size', '1280x720')
    enable_startup_diagnostics(emu)
    emu.run('logcat', '-c')
    output.mkdir(parents=True, exist_ok=True)
    stage_file = output / 'godot-error-stages.txt'
    stage_file.write_text('# Godot error counts by emulator smoke stage\n', encoding='utf-8')
    error_count = 0
    sha = hashlib.sha256(apk.read_bytes()).hexdigest()
    result = emu.run('install', '-r', str(apk), timeout=180)
    if 'Success' not in result:
        raise RuntimeError('APK installation did not report success')
    wait_after_emulator_install(emu, install_settle_seconds)
    launch = emu.run('shell', 'am', 'start', '-W', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.LAUNCHER', '-p', PACKAGE, timeout=120)
    if 'Error' in launch or 'Status: ok' not in launch:
        raise RuntimeError('launch did not report success')
    # Capture evidence even if a system dialog currently owns focus.
    before = wait_for_game_screen(emu, output / '01-game.png')
    report_startup_lifecycle(emu)
    report_startup_window_events(emu)
    emu.run('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    time.sleep(3)
    emu.require_running()
    paused = emu.screenshot(output / '02-pause.png')
    require_paused_view(before, paused)
    emu.run('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    time.sleep(3)
    emu.require_running()
    resumed = emu.screenshot(output / '03-resume.png')
    require_resumed_view(before, resumed)
    error_count = record_error_stage(emu, stage_file, 'initial pause/resume', error_count)
    # Fixed 1280x720 CI emulator geometry. Exercise the native touchscreen
    # buttons separately from Android Back; not a multi-touch or phone test.
    emu.run('shell', 'input', 'touchscreen', 'tap', '1195', '47')
    time.sleep(3)
    emu.require_running()
    touch_paused = emu.screenshot(output / '04-pause-touch.png')
    require_paused_view(before, touch_paused)
    emu.run('shell', 'input', 'touchscreen', 'tap', '640', '500')
    time.sleep(3)
    emu.require_running()
    touch_resumed = emu.screenshot(output / '05-resume-touch.png')
    require_resumed_view(before, touch_resumed)
    error_count = record_error_stage(emu, stage_file, 'touch pause/resume', error_count)
    # Hold an injected movement swipe while HOME backgrounds the game. This
    # is one finger on a disposable emulator, not a real multi-touch test.
    markers = ('VP_ANDROID_TOUCH_MOVED', 'VP_ANDROID_TOUCH_LOOKED', 'VP_ANDROID_MOTION_STOPPED')
    old_log = emu.run('logcat', '-d', '-s', 'godot:I', '*:S', timeout=30)
    if any(marker in old_log for marker in markers):
        raise RuntimeError('unexpected touch/motion marker before injected swipe')
    original_pid = emu.run('shell', 'pidof', PACKAGE)
    swipe = subprocess.Popen(
        [adb, '-s', SERIAL, 'shell', 'input', 'touchscreen', 'swipe', '160', '560', '160', '380', '20000'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_marker(emu, markers[0])
        pre_home = emu.screenshot(output / '06-moving-before-home.png')
        if swipe.poll() is not None:
            raise RuntimeError('movement swipe ended before backgrounding')
        emu.run('shell', 'input', 'keyevent', 'KEYCODE_HOME')
        wait_for_marker(emu, markers[2], require_focus=False)
        if swipe.wait(timeout=35) != 0:
            raise RuntimeError('movement swipe injection failed')
    finally:
        if swipe.poll() is None:
            swipe.terminate()
            try:
                swipe.wait(timeout=5)
            except subprocess.TimeoutExpired:
                swipe.kill()
                swipe.wait()
    if emu.run('shell', 'pidof', PACKAGE) != original_pid:
        raise RuntimeError('game process did not survive emulator backgrounding')
    foreground = emu.run('shell', 'am', 'start', '-W', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.LAUNCHER', '-p', PACKAGE, timeout=120)
    if 'Error' in foreground or 'Status: ok' not in foreground:
        raise RuntimeError('game foreground return did not report success')
    time.sleep(3)
    emu.require_running()
    if emu.run('shell', 'pidof', PACKAGE) != original_pid:
        raise RuntimeError('game was restarted instead of resuming from background')
    background_pause = emu.screenshot(output / '07-after-background.png')
    require_paused_view(pre_home, background_pause)
    emu.run('shell', 'input', 'touchscreen', 'tap', '640', '500')
    time.sleep(3)
    emu.require_running()
    after_background = emu.screenshot(output / '08-after-foreground-resume.png')
    require_resumed_view(pre_home, after_background)
    error_count = record_error_stage(emu, stage_file, 'background/foreground', error_count)
    emu.run('shell', 'input', 'touchscreen', 'swipe', '900', '350', '1050', '350', '1500', timeout=30)
    wait_for_marker(emu, markers[1])
    emu.screenshot(output / '09-after-look.png')
    emu.require_running()
    error_count = record_error_stage(emu, stage_file, 'single-finger look', error_count)
    if multitouch_dex is not None:
        exercise_emulator_multitouch(emu, multitouch_dex)
        error_count = record_error_stage(emu, stage_file, 'multitouch', error_count)
    exercise_emulator_settings_restart(emu, output)
    error_count = record_error_stage(emu, stage_file, 'settings restart', error_count)
    exercise_emulator_landscape_rotation(emu, output, touch_check=True)
    error_count = record_error_stage(emu, stage_file, 'rotation/touch/lifecycle', error_count)
    exercise_emulator_frame_monitor(emu, output)
    error_count = record_error_stage(emu, stage_file, 'frame monitor', error_count)
    probe_emulator_system_ui_interruption(emu, output)
    error_count = record_error_stage(emu, stage_file, 'system UI probe', error_count)
    exercise_emulator_cutout_insets(emu, output)
    error_count = record_error_stage(emu, stage_file, 'cutout probe', error_count)
    errors = godot_error_lines(emu.run('logcat', '-d', '-v', 'brief', '-s', 'godot:V', '*:S', timeout=30))
    if errors:
        raise RuntimeError(
            f'Godot emitted {len(errors)} runtime error line(s); see emulator diagnostics')
    print(f'::notice::Emulator installed APK SHA-256 {sha}; landscape {before["width"]}x{before["height"]}; Back, touch buttons, held-move background cancellation/resume and single-finger look checks passed.')
    print('Android emulator smoke passed; this is not a physical-device or performance test.')
    probe_emulator_multitouch(emu)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--multitouch-dex', type=Path, help='optional CI-only framework input injector')
    parser.add_argument('--install-settle-seconds', type=settle_seconds, default=0, help='experimental QEMU-only delay after APK install (0-30 seconds)')
    args = parser.parse_args()
    try:
        run_smoke(args.adb, args.apk, args.output, args.multitouch_dex, args.install_settle_seconds)
    except (RuntimeError, OSError, ValueError, zlib.error, subprocess.TimeoutExpired) as exc:
        print(f'FAIL: emulator smoke: {exc}', file=sys.stderr)
        screenshots = sorted(args.output.glob('*.png')) if args.output.is_dir() else []
        failure_diagnostics(args.adb, screenshots[-1] if screenshots else args.output / '01-game.png')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
