class_name FrameMonitor
extends RefCounted

# Rolling main-thread frame interval sample. This is not a GPU/presentation timer.
const CAPACITY := 600
const FRAME_30_FPS_US := 1000000.0 / 30.0
var _samples := PackedInt64Array()
var _next := 0
var _last_tick := -1
# Constant-space aggregates for all active intervals since enable/reset.
var _session_count := 0
var _session_total_us := 0
var _session_worst_us := 0
var _session_slow := 0

func clear() -> void:
	_samples.clear()
	_next = 0
	_last_tick = -1
	_session_count = 0
	_session_total_us = 0
	_session_worst_us = 0
	_session_slow = 0

# End the current segment on pause/background; retain the rolling sample but
# never count the gap or first frame after resume as a frame interval.
func break_segment() -> void:
	_last_tick = -1

func record_tick(ticks_us: int) -> void:
	if _last_tick >= 0 and ticks_us > _last_tick:
		var elapsed := ticks_us - _last_tick
		_session_count += 1
		_session_total_us += elapsed
		_session_worst_us = maxi(_session_worst_us, elapsed)
		if elapsed > FRAME_30_FPS_US:
			_session_slow += 1
		if _samples.size() < CAPACITY:
			_samples.append(elapsed)
		else:
			_samples[_next] = elapsed
		_next = (_next + 1) % CAPACITY
	_last_tick = ticks_us

func summary() -> Dictionary:
	if _samples.is_empty():
		return {"count": 0}
	var sorted := _samples.duplicate()
	sorted.sort()
	var total := 0
	var slow := 0
	for sample in _samples:
		total += sample
		if sample > FRAME_30_FPS_US:
			slow += 1
	var count := _samples.size()
	# Nearest-rank p95 (one-based rank, round up).
	var p95_index := ceili(count * 0.95) - 1
	return {
		"count": count,
		"fps": 1000000.0 * count / float(total),
		"p95_ms": sorted[p95_index] / 1000.0,
		"worst_ms": sorted[count - 1] / 1000.0,
		"slow": slow,
	}

# This is an aggregate over all active sampled intervals, not a per-frame
# history, GPU/presentation measurement, or sustained benchmark by itself.
func session_summary() -> Dictionary:
	if _session_count == 0:
		return {"count": 0}
	return {
		"count": _session_count,
		"fps": 1000000.0 * _session_count / float(_session_total_us),
		"elapsed_s": _session_total_us / 1000000.0,
		"worst_ms": _session_worst_us / 1000.0,
		"slow": _session_slow,
	}
