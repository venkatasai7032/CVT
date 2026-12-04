class_name VicePatrolGame
extends Node3D

var player: PatrolPlayer
var pivot: Node3D
var arm: SpringArm3D
var controls: TouchControls
var pause_ui: PauseUI
var title: Label
var hint: Label
var settings := GameSettings.new()
var frame_monitor := FrameMonitor.new()
var frame_monitor_enabled := false
var frame_monitor_label: Label
var frame_monitor_next_update := 0
# One non-sensitive marker per debug Android session, for emulator smoke tests.
var _android_touch_look_reported := false
var _android_frame_monitor_reported := false

func _ready() -> void:
	# Android Back is handled by the pause UI rather than quitting the app.
	get_tree().set_quit_on_go_back(false)
	var settings_result := settings.load_settings()
	# A non-sensitive test sentinel used only by the disposable Android debug
	# smoke, never a claim that every settings or device scenario works.
	if OS.has_feature("android") and OS.is_debug_build() and settings_result == OK and settings.look_level == 4 and settings.invert_vertical:
		print("VP_ANDROID_SETTINGS_RELOADED")
	_setup_environment()
	var city := CityBlockout.new()
	add_child(city)
	player = PatrolPlayer.new()
	player.name = "Officer"
	player.position = Vector3(0, 0.2, 0)
	add_child(player)
	_setup_camera()
	_setup_ui()
	player.camera_pivot = pivot
	player.controls = controls
	if OS.has_feature("android") and OS.is_debug_build():
		call_deferred("_mark_android_render_ready")

# CI uses this only as a readiness signal, not proof of presentation, correct
# graphics, or device performance. Release builds never emit it.
func _mark_android_render_ready() -> void:
	await RenderingServer.frame_post_draw
	print("VP_ANDROID_RENDER_READY")

func _setup_environment() -> void:
	var world := WorldEnvironment.new()
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color("b4cbd1")
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color("f5ddc5")
	environment.ambient_light_energy = 0.65
	environment.fog_enabled = true
	environment.fog_light_color = Color("c8b5aa")
	environment.fog_density = 0.0018
	world.environment = environment
	add_child(world)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-48, -32, 0)
	sun.light_color = Color("ffdcbb")
	sun.light_energy = 1.0
	sun.shadow_enabled = true
	add_child(sun)

func _setup_camera() -> void:
	pivot = Node3D.new()
	pivot.name = "CameraPivot"
	pivot.position = player.position + Vector3(0, 1.5, 0)
	add_child(pivot)
	arm = SpringArm3D.new()
	arm.spring_length = 6.5
	arm.rotation.x = -0.25
	arm.add_excluded_object(player.get_rid())
	pivot.add_child(arm)
	var camera := Camera3D.new()
	camera.fov = 60
	camera.near = 0.1
	camera.far = 500
	camera.current = true
	arm.add_child(camera)

func _setup_ui() -> void:
	var canvas := CanvasLayer.new()
	add_child(canvas)
	controls = TouchControls.new()
	canvas.add_child(controls)
	controls.look_changed.connect(_look)
	# Relayout/focus cancellation must not leave stale horizontal momentum.
	controls.touches_canceled.connect(player.stop_horizontal_motion)
	controls.movement_canceled.connect(player.stop_horizontal_motion)
	title = Label.new()
	title.text = "VICE PATROL  |  MOBILE FOUNDATION"
	title.position = Vector2(30, 24)
	title.add_theme_font_size_override("font_size", 20)
	title.clip_text = true
	title.mouse_filter = Control.MOUSE_FILTER_IGNORE
	canvas.add_child(title)
	hint = Label.new()
	hint.text = "LEFT: MOVE    RIGHT: LOOK    RUN: HOLD"
	hint.position = Vector2(30, 52)
	hint.add_theme_font_size_override("font_size", 14)
	hint.clip_text = true
	hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
	canvas.add_child(hint)
	frame_monitor_label = Label.new()
	frame_monitor_label.add_theme_font_size_override("font_size", 14)
	frame_monitor_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame_monitor_label.clip_text = true
	frame_monitor_label.visible = false
	canvas.add_child(frame_monitor_label)
	pause_ui = PauseUI.new()
	pause_ui.touch_controls = controls
	pause_ui.settings = settings
	pause_ui.game_paused.connect(player.stop_horizontal_motion)
	pause_ui.game_paused.connect(frame_monitor.break_segment)
	pause_ui.game_resumed.connect(frame_monitor.break_segment)
	pause_ui.frame_monitor_changed.connect(_set_frame_monitor)
	canvas.add_child(pause_ui)
	pause_ui.pause_button.resized.connect(_layout_ui)
	get_viewport().size_changed.connect(_layout_ui)
	controls.layout_changed.connect(_layout_ui)
	controls.exclusion_changed.connect(_layout_ui)
	_layout_ui()

func _layout_ui(safe := Rect2()) -> void:
	if safe.size.x <= 0.0 or safe.size.y <= 0.0:
		safe = MobileSafeArea.current(get_viewport())
	# Reserve the pause button's whole column so labels cannot visually cover
	# it on narrow screens; hide optional labels when usable space is too small.
	var margin_x := minf(30.0, safe.size.x / 10.0)
	var margin_y := minf(24.0, safe.size.y / 10.0)
	var x := safe.position.x + margin_x
	var y := safe.position.y + margin_y
	var right := safe.end.x - margin_x
	if pause_ui and pause_ui.pause_button:
		right = minf(right, pause_ui.pause_button.get_global_rect().position.x - 8.0)
	var width := maxf(0.0, right - x)
	var bottom := safe.end.y - margin_y
	var title_height := title.get_combined_minimum_size().y
	var hint_height := hint.get_combined_minimum_size().y
	var monitor_height := frame_monitor_label.get_combined_minimum_size().y
	title.position = Vector2(x, y)
	title.size = Vector2(width, title_height)
	title.visible = width >= 160.0 and y + title_height <= bottom and not _overlaps_idle_guides(title.get_global_rect())
	var hint_y := y + title_height + 4.0
	hint.position = Vector2(x, hint_y)
	hint.size = Vector2(width, hint_height)
	hint.visible = title.visible and width >= 250.0 and hint_y + hint_height <= bottom and not _overlaps_idle_guides(hint.get_global_rect())
	var monitor_y := hint_y + hint_height + 8.0
	frame_monitor_label.position = Vector2(x, monitor_y)
	frame_monitor_label.size = Vector2(width, monitor_height)
	frame_monitor_label.visible = frame_monitor_enabled and hint.visible and safe.size.x >= 500.0 and safe.size.y >= 180.0 and width >= 300.0 and monitor_y + monitor_height <= bottom and not _overlaps_idle_guides(frame_monitor_label.get_global_rect())

# Check the guides' bounding boxes rather than text glyphs; a moving joystick
# can still pass over a label when the player starts it elsewhere.
func _overlaps_idle_guides(rect: Rect2) -> bool:
	if not controls:
		return false
	var scale := controls.control_scale()
	var joy_radius := (controls.joystick_radius + controls.JOYSTICK_OUTLINE_MARGIN) * scale
	var run_radius := (controls.SPRINT_VISUAL_RADIUS + controls.SPRINT_OUTLINE_MARGIN) * scale
	var joy_rect := Rect2(controls.joystick_guide() - Vector2.ONE * joy_radius, Vector2.ONE * 2.0 * joy_radius)
	var run_rect := Rect2(controls.sprint_center() - Vector2.ONE * run_radius, Vector2.ONE * 2.0 * run_radius)
	return rect.intersects(joy_rect) or rect.intersects(run_rect)

func _set_frame_monitor(enabled: bool) -> void:
	frame_monitor_enabled = enabled
	_android_frame_monitor_reported = false
	frame_monitor.clear()
	frame_monitor_next_update = 0
	frame_monitor_label.text = "Frame monitor: collecting..."
	if OS.has_feature("android") and OS.is_debug_build():
		print("VP_ANDROID_FRAME_MONITOR_ENABLED" if enabled else "VP_ANDROID_FRAME_MONITOR_DISABLED")
	_layout_ui()

func _look(relative: Vector2) -> void:
	pivot.rotate_y(-relative.x * settings.sensitivity())
	var vertical := -1.0 if settings.invert_vertical else 1.0
	arm.rotation.x = clampf(arm.rotation.x - relative.y * settings.sensitivity() * vertical, -1.05, 0.2)
	if not _android_touch_look_reported and OS.has_feature("android") and OS.is_debug_build() and absf(relative.x) > 0.01:
		_android_touch_look_reported = true
		print("VP_ANDROID_TOUCH_LOOKED")

func _process(delta: float) -> void:
	if frame_monitor_enabled:
		var now := Time.get_ticks_usec()
		frame_monitor.record_tick(now)
		if now >= frame_monitor_next_update:
			frame_monitor_next_update = now + 500000
			var report := frame_monitor.summary()
			if report.count > 0:
				var session := frame_monitor.session_summary()
				frame_monitor_label.text = "MAIN last %d: %.1ffps  p95 %.1fms  max %.1fms\nSESSION %.0fs / %d: %.1ffps  >33.3ms %d  max %.1fms" % [report.count, report.fps, report.p95_ms, report.worst_ms, session.elapsed_s, session.count, session.fps, session.slow, session.worst_ms]
				# The two-line text can change the label height and safe-area fit.
				_layout_ui()
				if not _android_frame_monitor_reported:
					_android_frame_monitor_reported = true
					if OS.has_feature("android") and OS.is_debug_build():
						print("VP_ANDROID_FRAME_MONITOR_READY")
	if player and pivot:
		var target := player.global_position + Vector3(0, 1.5, 0)
		pivot.global_position = pivot.global_position.lerp(target, 1.0 - exp(-10.0 * delta))
