class_name PauseUI
extends Control

signal game_paused
signal game_resumed
signal frame_monitor_changed(enabled: bool)

const DEBUG_LAYOUT_MARKER := "VP_ANDROID_PAUSE_LAYOUT"

var touch_controls: TouchControls
var settings: GameSettings
var pause_button: Button
var overlay: ColorRect
var panel: VBoxContainer
var resume_button: Button
var sensitivity_label: Label
var invert_toggle: MobileTouchButton
var monitor_toggle: MobileTouchButton
var save_status: Label
var touch_buttons: Array[MobileTouchButton] = []
var _last_layout: Array = []

static func format_debug_layout(monitor: Rect2, resume: Rect2) -> String:
	return "%s MONITOR %d %d %d %d RESUME %d %d %d %d" % [
		DEBUG_LAYOUT_MARKER,
		roundi(monitor.position.x), roundi(monitor.position.y),
		roundi(monitor.size.x), roundi(monitor.size.y),
		roundi(resume.position.x), roundi(resume.position.y),
		roundi(resume.size.x), roundi(resume.size.y),
	]

func _report_debug_layout() -> void:
	if not (OS.has_feature("android") and OS.is_debug_build()):
		return
	if monitor_toggle == null or resume_button == null:
		return
	print(format_debug_layout(monitor_toggle.get_global_rect(), resume_button.get_global_rect()))

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	pause_button = MobileTouchButton.new()
	touch_buttons.append(pause_button as MobileTouchButton)
	pause_button.text = "PAUSE"
	pause_button.size = Vector2(130, 54)
	pause_button.pressed.connect(pause_game)
	add_child(pause_button)
	overlay = ColorRect.new()
	overlay.color = Color(0.02, 0.04, 0.07, 0.85)
	overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	overlay.visible = false
	add_child(overlay)
	overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	panel = VBoxContainer.new()
	panel.custom_minimum_size = Vector2(320, 0)
	panel.add_theme_constant_override("separation", 12)
	overlay.add_child(panel)
	var title := Label.new()
	title.text = "PAUSED"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 28)
	panel.add_child(title)
	var sensitivity_row := HBoxContainer.new()
	panel.add_child(sensitivity_row)
	var decrease := MobileTouchButton.new()
	touch_buttons.append(decrease)
	decrease.text = "−"
	decrease.custom_minimum_size = Vector2(64, 54)
	decrease.pressed.connect(_change_sensitivity.bind(-1))
	sensitivity_row.add_child(decrease)
	sensitivity_label = Label.new()
	sensitivity_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sensitivity_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sensitivity_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	sensitivity_row.add_child(sensitivity_label)
	var increase := MobileTouchButton.new()
	touch_buttons.append(increase)
	increase.text = "+"
	increase.custom_minimum_size = Vector2(64, 54)
	increase.pressed.connect(_change_sensitivity.bind(1))
	sensitivity_row.add_child(increase)
	invert_toggle = MobileTouchButton.new()
	touch_buttons.append(invert_toggle)
	invert_toggle.toggle_mode = true
	invert_toggle.custom_minimum_size = Vector2(220, 54)
	invert_toggle.toggled.connect(_set_invert)
	panel.add_child(invert_toggle)
	if OS.is_debug_build():
		monitor_toggle = MobileTouchButton.new()
		touch_buttons.append(monitor_toggle)
		monitor_toggle.toggle_mode = true
		monitor_toggle.custom_minimum_size = Vector2(220, 54)
		monitor_toggle.text = "FRAME MONITOR: OFF"
		monitor_toggle.toggled.connect(_set_frame_monitor)
		panel.add_child(monitor_toggle)
	save_status = Label.new()
	save_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	save_status.add_theme_font_size_override("font_size", 13)
	panel.add_child(save_status)
	resume_button = MobileTouchButton.new()
	touch_buttons.append(resume_button as MobileTouchButton)
	resume_button.text = "RESUME"
	resume_button.custom_minimum_size = Vector2(220, 64)
	resume_button.pressed.connect(resume_game)
	panel.add_child(resume_button)
	_refresh_settings()
	# Font/theme/container sizes can settle after _ready or change later.
	panel.resized.connect(_on_controls_resized)
	pause_button.resized.connect(_on_controls_resized)
	get_viewport().size_changed.connect(_on_viewport_or_safe_area_changed)
	if touch_controls:
		touch_controls.layout_changed.connect(_on_viewport_or_safe_area_changed)
	refresh_layout()

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		if is_inside_tree() and overlay:
			pause_game()
	elif what == NOTIFICATION_WM_GO_BACK_REQUEST and is_inside_tree() and overlay:
		_toggle_pause()

func _toggle_pause() -> void:
	if get_tree().paused:
		resume_game()
	else:
		pause_game()

# Gameplay controls stop processing when paused, but the window's canvas-to-
# screen transform may still change without a logical viewport resize. Refresh
# before GUI dispatch, so a release cannot activate a stale button press.
func _input(_event: InputEvent) -> void:
	if get_tree().paused and touch_controls:
		touch_controls._check_screen_transform()

func _process(_delta: float) -> void:
	if get_tree().paused and touch_controls:
		touch_controls._check_screen_transform()

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		_toggle_pause()
		get_viewport().set_input_as_handled()

func _refresh_settings() -> void:
	if not settings:
		return
	sensitivity_label.text = "LOOK  %d / 5" % settings.look_level
	invert_toggle.set_pressed_no_signal(settings.invert_vertical)
	invert_toggle.text = "VERTICAL LOOK: INVERTED" if settings.invert_vertical else "VERTICAL LOOK: NORMAL"

func _save_settings() -> void:
	var result := settings.save_settings()
	save_status.text = "" if result == OK else "Settings could not be saved"

func _change_sensitivity(amount: int) -> void:
	settings.set_look_level(settings.look_level + amount)
	_refresh_settings()
	_save_settings()

func _set_invert(enabled: bool) -> void:
	settings.invert_vertical = enabled
	_refresh_settings()
	_save_settings()

func _set_frame_monitor(enabled: bool) -> void:
	monitor_toggle.text = "FRAME MONITOR: ON" if enabled else "FRAME MONITOR: OFF"
	frame_monitor_changed.emit(enabled)

func _cancel_button_touches() -> void:
	for button in touch_buttons:
		button.cancel_touch()

func _on_controls_resized() -> void:
	# Containers can reflow their children even if the calculated minimum size
	# stays the same. No held touch should survive that change in geometry.
	_cancel_button_touches()
	refresh_layout()

func _on_viewport_or_safe_area_changed() -> void:
	# Stretch/letterbox transforms can change while logical bounds stay equal.
	_cancel_button_touches()
	refresh_layout()

func refresh_layout() -> void:
	apply_safe_layout(MobileSafeArea.current(get_viewport()))

func apply_safe_layout(safe: Rect2) -> void:
	if safe.size.x <= 0.0 or safe.size.y <= 0.0:
		return
	# Fit controls into unusually small safe regions instead of placing them
	# outside the visible area. Small controls still need real device UX review.
	var margin := Vector2(minf(20.0, safe.size.x / 8.0), minf(20.0, safe.size.y / 8.0))
	var available := safe.size - margin * 2.0
	var pause_size := pause_button.size.max(Vector2.ONE)
	var pause_scale := minf(1.0, minf(available.x / pause_size.x, available.y / pause_size.y))
	var drawn_pause_size := pause_size * pause_scale
	var pause_position := Vector2(safe.end.x - margin.x - drawn_pause_size.x, safe.position.y + margin.y)
	var panel_size := panel.size.max(panel.get_combined_minimum_size()).max(Vector2.ONE)
	var panel_scale := minf(1.0, minf(available.x / panel_size.x, available.y / panel_size.y))
	var panel_position := safe.get_center() - panel_size * panel_scale / 2.0
	var new_layout := [pause_position, pause_size, pause_scale, panel_position, panel_size, panel_scale]
	if not _last_layout.is_empty() and new_layout != _last_layout:
		# A button can move under a held finger during rotation or a size change.
		# Never activate it on a release from the old geometry.
		_cancel_button_touches()
	_last_layout = new_layout
	pause_button.scale = Vector2.ONE * pause_scale
	pause_button.position = pause_position
	panel.scale = Vector2.ONE * panel_scale
	panel.position = panel_position
	if touch_controls:
		touch_controls.set_pause_exclusion(Rect2(pause_button.position, drawn_pause_size))
	_report_debug_layout()

func pause_game() -> void:
	var debug_three_held := false
	if touch_controls:
		if OS.has_feature("android") and OS.is_debug_build():
			debug_three_held = touch_controls._debug_capture_pause_held()
		touch_controls.reset_touches()
		if debug_three_held and touch_controls._debug_pause_controls_clear():
			print("VP_ANDROID_PAUSE_HELD_CONTROLS_CLEARED")
	game_paused.emit()
	get_tree().paused = true
	overlay.visible = true
	pause_button.visible = false

func resume_game() -> void:
	if touch_controls:
		touch_controls.reset_touches()
		if OS.has_feature("android") and OS.is_debug_build() and touch_controls._debug_pause_move >= 0:
			touch_controls._debug_pause_resumed = true
	get_tree().paused = false
	game_resumed.emit()
	overlay.visible = false
	pause_button.visible = true
