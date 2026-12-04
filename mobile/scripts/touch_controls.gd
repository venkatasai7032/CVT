class_name TouchControls
extends Control

signal look_changed(relative: Vector2)
signal layout_changed
signal exclusion_changed
signal touches_canceled
signal movement_canceled
const SAFE_AREA_MARKER := "VP_ANDROID_SAFE_AREA"
var movement := Vector2.ZERO
var sprinting := false
var joystick_finger := -1
var look_finger := -1
var sprint_finger := -1
var joystick_origin := Vector2.ZERO
var joystick_current := Vector2.ZERO
var joystick_radius := 80.0
const JOYSTICK_KNOB_RADIUS := 30.0
const JOYSTICK_OUTLINE_MARGIN := 1.0
const SPRINT_VISUAL_RADIUS := 55.0
const SPRINT_OUTLINE_MARGIN := 1.0
const SPRINT_HIT_RADIUS := 65.0
# Extra space also keeps RUN's larger hit target out of the movement zone.
const CONTROL_GAP := 20.0
const PAUSE_CLEARANCE := 8.0
var safe_rect := Rect2()
var exclusion_rect := Rect2()
var _screen_transform := Transform2D.IDENTITY
# Non-sensitive, once-per-session Android debug smoke marker only.
var _android_multi_touch_stage := 0
var _debug_pause_move := -1
var _debug_pause_look := -1
var _debug_pause_resumed := false
var _debug_pause_move_seen := false
var _debug_pause_look_seen := false

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_screen_transform = get_viewport().get_screen_transform()
	get_viewport().size_changed.connect(refresh_layout)
	# A landscape flip can change the safe area without a resize. The timer
	# must run even when paused, without enabling gameplay input while paused.
	var layout_timer := Timer.new()
	layout_timer.name = "SafeAreaTimer"
	layout_timer.wait_time = 0.5
	layout_timer.process_mode = Node.PROCESS_MODE_ALWAYS
	layout_timer.timeout.connect(_check_safe_area)
	add_child(layout_timer)
	layout_timer.start()
	refresh_layout()

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_APPLICATION_PAUSED:
		reset_touches()
	elif what == NOTIFICATION_APPLICATION_RESUMED and is_inside_tree():
		refresh_layout()

func _check_safe_area() -> void:
	if MobileSafeArea.current(get_viewport()) != safe_rect:
		refresh_layout()

func _process(_delta: float) -> void:
	_check_screen_transform()

func _check_screen_transform() -> void:
	# Window stretching can change without changing the logical viewport size.
	if get_viewport().get_screen_transform() != _screen_transform:
		refresh_layout()

# Integer canvas-pixel layout observation for the disposable Android smoke.
# This is geometry only, not a touch coordinate or device identifier.
static func format_safe_area_marker(safe: Rect2) -> String:
	return "%s %d %d %d %d" % [
		SAFE_AREA_MARKER, roundi(safe.position.x), roundi(safe.position.y),
		roundi(safe.size.x), roundi(safe.size.y),
	]


func refresh_layout() -> void:
	_screen_transform = get_viewport().get_screen_transform()
	reset_touches()
	safe_rect = MobileSafeArea.current(get_viewport())
	layout_changed.emit()
	queue_redraw()
	if OS.has_feature("android") and OS.is_debug_build():
		print(format_safe_area_marker(safe_rect))

# PAUSE geometry participates in the movement/RUN layout. If it changes
# independently of the safe area, old gameplay touches must not keep using
# stale control regions or scaled joystick distances.
func set_pause_exclusion(rect: Rect2) -> void:
	if exclusion_rect == rect:
		return
	exclusion_rect = rect
	if joystick_finger != -1 or look_finger != -1 or sprint_finger != -1:
		reset_touches()
	exclusion_changed.emit()
	queue_redraw()

func reset_touches() -> void:
	# A lifecycle/layout cancellation cannot satisfy a staged release test.
	if _android_multi_touch_stage < 4:
		_android_multi_touch_stage = 0
	joystick_finger = -1
	look_finger = -1
	sprint_finger = -1
	movement = Vector2.ZERO
	sprinting = false
	touches_canceled.emit()
	queue_redraw()

# Scale the touch HUD only when the safe area is too small for both circles.
# Tiny screens can still be unusable; scaling avoids drawing outside the area.
func control_scale() -> float:
	if safe_rect.size.x <= 0.0 or safe_rect.size.y <= 0.0:
		return 1.0
	var j := joystick_radius + JOYSTICK_OUTLINE_MARGIN
	var r := SPRINT_VISUAL_RADIUS + SPRINT_OUTLINE_MARGIN
	var available_height := safe_rect.end.y - controls_top()
	return minf(1.0, minf(safe_rect.size.x / (2.0 * (j + r) + CONTROL_GAP), available_height / (2.0 * j)))

# Reserve space below the pause button, so narrow layouts do not place either
# touch visual beneath it. If nothing fits below, fall back to safe bounds.
func controls_top() -> float:
	if exclusion_rect.intersects(safe_rect) and exclusion_rect.end.x > safe_rect.get_center().x:
		var below_pause := exclusion_rect.end.y + PAUSE_CLEARANCE
		if below_pause < safe_rect.end.y:
			return maxf(safe_rect.position.y, below_pause)
	return safe_rect.position.y

func movement_zone() -> Rect2:
	var s := control_scale()
	var j := (joystick_radius + JOYSTICK_OUTLINE_MARGIN) * s
	var r := (SPRINT_VISUAL_RADIUS + SPRINT_OUTLINE_MARGIN) * s
	var gap := CONTROL_GAP * s
	var split := clampf(safe_rect.get_center().x, safe_rect.position.x + 2.0 * j + gap / 2.0, safe_rect.end.x - 2.0 * r - gap / 2.0)
	var top := controls_top()
	return Rect2(Vector2(safe_rect.position.x, top), Vector2(split - gap / 2.0 - safe_rect.position.x, safe_rect.end.y - top))

func sprint_zone() -> Rect2:
	var start := movement_zone().end.x + CONTROL_GAP * control_scale()
	var top := controls_top()
	return Rect2(Vector2(start, top), Vector2(safe_rect.end.x - start, safe_rect.end.y - top))

func sprint_center() -> Vector2:
	var s := control_scale()
	var preferred := safe_rect.end - Vector2(105.0, 100.0) * s
	return TouchMath.clamp_disc_center(preferred, sprint_zone(), (SPRINT_VISUAL_RADIUS + SPRINT_OUTLINE_MARGIN) * s)

func joystick_guide() -> Vector2:
	var s := control_scale()
	var preferred := safe_rect.position + Vector2(125.0 * s, safe_rect.size.y - 120.0 * s)
	return TouchMath.clamp_disc_center(preferred, movement_zone(), (joystick_radius + JOYSTICK_OUTLINE_MARGIN) * s)

func joystick_draw_origin() -> Vector2:
	return TouchMath.clamp_disc_center(joystick_origin, movement_zone(), (joystick_radius + JOYSTICK_OUTLINE_MARGIN) * control_scale()) if joystick_finger != -1 else joystick_guide()

func joystick_draw_offset() -> Vector2:
	if joystick_finger == -1:
		return Vector2.ZERO
	return (joystick_current - joystick_origin).limit_length(maxf(joystick_radius - JOYSTICK_KNOB_RADIUS, 0.0) * control_scale())

# A look drag while three distinct native touch IDs own move, look and RUN.
# This predicate is independently testable without enabling Android markers.
func _simultaneous_gameplay_look(index: int, relative: Vector2) -> bool:
	return index == look_finger and look_finger >= 0 and joystick_finger >= 0 and sprint_finger >= 0 and joystick_finger != look_finger and joystick_finger != sprint_finger and look_finger != sprint_finger and sprinting and movement.length() > 0.15 and relative.length() > 0.01

# CI-only diagnostic: remember the two active IDs across pause without logging
# them, then confirm stale drags are received but own no gameplay controls.
func _debug_capture_pause_held() -> bool:
	_debug_pause_move = -1
	_debug_pause_look = -1
	_debug_pause_resumed = false
	_debug_pause_move_seen = false
	_debug_pause_look_seen = false
	if joystick_finger < 0 or look_finger < 0 or sprint_finger < 0 or joystick_finger == look_finger or joystick_finger == sprint_finger or look_finger == sprint_finger or not sprinting or movement.length() <= 0.15:
		return false
	_debug_pause_move = joystick_finger
	_debug_pause_look = look_finger
	return true

func _debug_pause_controls_clear() -> bool:
	return joystick_finger == -1 and look_finger == -1 and sprint_finger == -1 and movement == Vector2.ZERO and not sprinting

func _debug_observe_stale_drag(index: int) -> bool:
	if not _debug_pause_resumed or not _debug_pause_controls_clear():
		return false
	if index == _debug_pause_move:
		_debug_pause_move_seen = true
	if index == _debug_pause_look:
		_debug_pause_look_seen = true
	if _debug_pause_move_seen and _debug_pause_look_seen:
		_debug_pause_resumed = false
		return true
	return false

# Android debug-only observation state. Each transition follows actual game
# state after an input event; no coordinates or finger IDs are logged.
func _multi_touch_debug_look(index: int, relative: Vector2) -> String:
	if _android_multi_touch_stage == 0 and _simultaneous_gameplay_look(index, relative):
		_android_multi_touch_stage = 1
		return "VP_ANDROID_MULTI_TOUCH_LOOK_MOVE_RUN"
	if _android_multi_touch_stage == 1 and index == look_finger and look_finger >= 0 and joystick_finger >= 0 and look_finger != joystick_finger and sprint_finger == -1 and not sprinting and movement.length() > 0.15 and relative.length() > 0.01:
		_android_multi_touch_stage = 2
		return "VP_ANDROID_MULTI_TOUCH_AFTER_RUN_RELEASE"
	return ""

func _multi_touch_debug_release(released_look: bool, released_move: bool, canceled: bool) -> String:
	if canceled or (_android_multi_touch_stage == 1 and (released_look or released_move)) or (_android_multi_touch_stage == 2 and released_move):
		if _android_multi_touch_stage < 4:
			_android_multi_touch_stage = 0
		return ""
	if _android_multi_touch_stage == 2 and released_look and look_finger == -1 and joystick_finger >= 0 and movement.length() > 0.15 and sprint_finger == -1 and not sprinting:
		_android_multi_touch_stage = 3
		return "VP_ANDROID_MULTI_TOUCH_AFTER_LOOK_RELEASE"
	if _android_multi_touch_stage == 3 and released_move and joystick_finger == -1 and look_finger == -1 and sprint_finger == -1 and movement == Vector2.ZERO and not sprinting:
		_android_multi_touch_stage = 4
		return "VP_ANDROID_MULTI_TOUCH_ALL_RELEASED"
	return ""

func _input(event: InputEvent) -> void:
	_check_screen_transform()
	if event is InputEventScreenTouch:
		var touch := event as InputEventScreenTouch
		if touch.pressed:
			if not safe_rect.has_point(touch.position) or exclusion_rect.has_point(touch.position):
				return
			if touch.position.distance_to(sprint_center()) <= SPRINT_HIT_RADIUS * control_scale():
				# Extra taps on RUN must not be captured as camera-look fingers.
				if sprint_finger == -1:
					sprint_finger = touch.index
					sprinting = true
			elif touch.position.x < movement_zone().end.x + CONTROL_GAP * control_scale() / 2.0 and joystick_finger == -1:
				joystick_finger = touch.index
				joystick_origin = touch.position
				joystick_current = touch.position
			elif touch.position.x >= movement_zone().end.x + CONTROL_GAP * control_scale() / 2.0 and look_finger == -1:
				look_finger = touch.index
		else:
			var released_look := touch.index == look_finger and look_finger >= 0
			var released_move := touch.index == joystick_finger and joystick_finger >= 0
			if touch.index == joystick_finger:
				joystick_finger = -1
				movement = Vector2.ZERO
				# A system-canceled gesture should not coast under stale inertia.
				# A normal lift keeps the player's usual deceleration.
				if touch.canceled:
					movement_canceled.emit()
			if touch.index == look_finger:
				look_finger = -1
			if touch.index == sprint_finger:
				sprint_finger = -1
				sprinting = false
			if OS.has_feature("android") and OS.is_debug_build():
				var release_marker := _multi_touch_debug_release(released_look, released_move, touch.canceled)
				if not release_marker.is_empty():
					print(release_marker)
		queue_redraw()
	elif event is InputEventScreenDrag:
		var drag := event as InputEventScreenDrag
		if drag.index == joystick_finger:
			joystick_current = drag.position
			movement = TouchMath.joystick(joystick_current - joystick_origin, joystick_radius * control_scale())
			queue_redraw()
		elif drag.index == look_finger:
			look_changed.emit(drag.relative)
			if OS.has_feature("android") and OS.is_debug_build():
				var look_marker := _multi_touch_debug_look(drag.index, drag.relative)
				if not look_marker.is_empty():
					print(look_marker)
		if OS.has_feature("android") and OS.is_debug_build() and _debug_observe_stale_drag(drag.index):
			print("VP_ANDROID_PAUSE_STALE_DRAGS_IGNORED")

func _draw() -> void:
	var origin := joystick_draw_origin()
	var offset := joystick_draw_offset()
	var s := control_scale()
	draw_circle(origin, joystick_radius * s, Color(0.04, 0.08, 0.12, 0.30))
	draw_arc(origin, joystick_radius * s, 0, TAU, 48, Color(1, 1, 1, 0.4), 2.0 * s)
	draw_circle(origin + offset, JOYSTICK_KNOB_RADIUS * s, Color(1, 1, 1, 0.65))
	draw_circle(sprint_center(), SPRINT_VISUAL_RADIUS * s, Color(0.95, 0.3, 0.52, 0.65 if sprinting else 0.35))
	draw_arc(sprint_center(), SPRINT_VISUAL_RADIUS * s, 0, TAU, 48, Color(1, 1, 1, 0.55), 2.0 * s)
	draw_string(ThemeDB.fallback_font, sprint_center() + Vector2(-27, 7) * s, "RUN", HORIZONTAL_ALIGNMENT_LEFT, -1, maxi(1, roundi(20 * s)), Color.WHITE)
