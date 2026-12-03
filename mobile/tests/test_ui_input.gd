extends SceneTree

class FailedUISettings extends GameSettings:
	func _replace_settings(_staged: String, _path: String) -> Error:
		return ERR_CANT_CREATE

const TEST_PATH := "user://vice-patrol-test-ui.cfg"
var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func click(pos: Vector2) -> void:
	for down in [true, false]:
		var event := InputEventMouseButton.new()
		event.button_index = MOUSE_BUTTON_LEFT
		event.pressed = down
		event.position = pos
		event.global_position = pos
		root.push_input(event, true)

func escape_key() -> void:
	for down in [true, false]:
		var event := InputEventKey.new()
		event.keycode = KEY_ESCAPE
		event.pressed = down
		root.push_input(event, true)

func touch(index: int, pos: Vector2, down: bool, canceled: bool = false) -> void:
	var event := InputEventScreenTouch.new()
	event.index = index
	event.position = pos
	event.pressed = down
	event.canceled = canceled
	root.push_input(event, true)

func drag(index: int, pos: Vector2) -> void:
	var event := InputEventScreenDrag.new()
	event.index = index
	event.position = pos
	root.push_input(event, true)

func run_test() -> void:
	root.size = Vector2i(1280, 720)
	var scene := load("res://scenes/main.tscn") as PackedScene
	if not scene:
		printerr("FAIL: cannot load scene")
		quit(1)
		return
	var game := scene.instantiate() as VicePatrolGame
	DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	game.settings.storage_path = TEST_PATH
	root.add_child(game)
	await process_frame
	await process_frame
	check(not is_quit_on_go_back(), "Android back does not quit the SceneTree")
	check(not ProjectSettings.get_setting("application/config/quit_on_go_back", true), "Android back quit disabled in project")
	# Android dispatches a window notification, distinct from desktop Escape.
	game.pause_ui.notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	check(paused and game.pause_ui.overlay.visible, "back notification pauses")
	game.pause_ui.notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	check(not paused and not game.pause_ui.overlay.visible, "back notification resumes")
	escape_key()
	check(paused, "desktop Escape still pauses")
	escape_key()
	check(not paused, "desktop Escape still resumes")
	var pause_point := game.pause_ui.pause_button.get_global_rect().get_center()
	click(pause_point)
	await process_frame
	check(paused and game.pause_ui.overlay.visible, "pause button receives GUI input")
	if paused:
		await process_frame
		var resume_point := game.pause_ui.resume_button.get_global_rect().get_center()
		click(resume_point)
		await process_frame
		check(not paused and not game.pause_ui.overlay.visible, "resume button receives GUI input while paused")
	else:
		check(false, "resume test skipped because pause failed")
	# Keep the first finger on the movement pad, then use other fingers for UI.
	var movement_point := Vector2(120, 400)
	touch(1, movement_point, true)
	check(game.controls.joystick_finger == 1, "movement finger is held")
	touch(2, pause_point, true)
	touch(2, pause_point, false)
	await process_frame
	check(paused and game.controls.joystick_finger == -1, "second finger pauses and clears movement")
	# Simulate a changed safe rectangle with no viewport resize. The timer must
	# repair it even while gameplay is paused; desktop returns viewport bounds.
	game.controls.safe_rect = Rect2(20, 0, 1000, 720)
	await create_timer(0.65, true).timeout
	check(game.controls.safe_rect == root.get_visible_rect(), "safe area is rechecked while paused")
	check(paused and game.controls.joystick_finger == -1, "safe area timer does not resume or enable movement")
	touch(10, movement_point, true)
	check(game.controls.joystick_finger == -1, "gameplay input remains disabled while paused")
	touch(10, movement_point, false)
	await process_frame
	var invert_point := game.pause_ui.invert_toggle.get_global_rect().get_center()
	var was_inverted := game.settings.invert_vertical
	touch(3, invert_point, true)
	check(game.pause_ui.invert_toggle.touch_index == 3 and game.pause_ui.invert_toggle.touch_inside, "touch press enters highlighted state")
	drag(3, Vector2(10, 10))
	check(not game.pause_ui.invert_toggle.touch_inside, "drag outside removes touch highlight")
	drag(3, invert_point)
	check(game.pause_ui.invert_toggle.touch_inside, "drag back restores touch highlight")
	# A second finger cannot steal the first finger's press or toggle the setting.
	touch(16, invert_point, true)
	touch(16, invert_point, false)
	check(game.pause_ui.invert_toggle.touch_index == 3 and game.settings.invert_vertical == was_inverted, "second finger cannot activate or steal a button")
	touch(3, invert_point, false)
	check(game.pause_ui.invert_toggle.touch_index == -1 and not game.pause_ui.invert_toggle.touch_inside, "release clears touch highlight")
	await process_frame
	check(game.settings.invert_vertical != was_inverted, "independent touch toggles inversion once")
	var saved := GameSettings.new()
	check(saved.load_settings(game.settings.storage_path) == OK and saved.invert_vertical == game.settings.invert_vertical, "UI settings persist")
	touch(4, invert_point, true)
	touch(4, invert_point, false, true)
	check(game.settings.invert_vertical != was_inverted and not game.pause_ui.invert_toggle.touch_inside, "canceled touch clears highlight and does not toggle")
	# The release is still routed to the original button, but must not activate
	# when the finger ends outside it or after the app loses focus.
	touch(6, invert_point, true)
	touch(6, Vector2(10, 10), false)
	check(game.settings.invert_vertical != was_inverted, "release outside does not toggle")
	touch(7, invert_point, true)
	game.pause_ui.invert_toggle.notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
	touch(7, invert_point, false)
	check(game.settings.invert_vertical != was_inverted and game.pause_ui.invert_toggle.touch_index == -1 and not game.pause_ui.invert_toggle.touch_inside, "focus loss cancels a held button and highlight")
	var increase := game.pause_ui.sensitivity_label.get_parent().get_child(2) as MobileTouchButton
	game.settings.set_look_level(3)
	var level_before := game.settings.look_level
	touch(8, increase.get_global_rect().get_center(), true)
	touch(8, increase.get_global_rect().get_center(), false)
	check(game.settings.look_level == mini(level_before + 1, GameSettings.MAX_LEVEL), "sensitivity button accepts touch")
	# Hiding the overlay invalidates any in-progress press.
	touch(9, invert_point, true)
	game.pause_ui.overlay.visible = false
	game.pause_ui.overlay.visible = true
	touch(9, invert_point, false)
	check(game.settings.invert_vertical != was_inverted and game.pause_ui.invert_toggle.touch_index == -1 and not game.pause_ui.invert_toggle.touch_inside, "hidden button cancels a held touch and highlight")
	# A button disabled during a held touch must not activate on release.
	touch(17, invert_point, true)
	game.pause_ui.invert_toggle.disabled = true
	touch(17, invert_point, false)
	check(game.settings.invert_vertical != was_inverted and game.pause_ui.invert_toggle.touch_index == -1, "disabled button cancels a held touch")
	game.pause_ui.invert_toggle.disabled = false
	touch(18, invert_point, true)
	touch(18, invert_point, false)
	check(game.settings.invert_vertical == was_inverted, "re-enabled button accepts a fresh touch")
	# A failed replace shows a user-facing save error and keeps old disk data.
	var before_failed_save := GameSettings.new()
	check(before_failed_save.load_settings(TEST_PATH) == OK, "read settings before simulated save failure")
	var failed_settings := FailedUISettings.new()
	failed_settings.storage_path = TEST_PATH
	failed_settings.look_level = game.settings.look_level
	failed_settings.invert_vertical = game.settings.invert_vertical
	game.pause_ui.settings = failed_settings
	var increase_pos := increase.get_global_rect().get_center()
	touch(19, increase_pos, true)
	touch(19, increase_pos, false)
	check(not game.pause_ui.save_status.text.is_empty(), "save failure is shown in menu")
	var after_failed_save := GameSettings.new()
	check(after_failed_save.load_settings(TEST_PATH) == OK and after_failed_save.look_level == before_failed_save.look_level and after_failed_save.invert_vertical == before_failed_save.invert_vertical, "failed UI save preserves disk settings")
	game.pause_ui.settings = game.settings
	increase_pos = increase.get_global_rect().get_center()
	touch(22, increase_pos, true)
	touch(22, increase_pos, false)
	check(game.pause_ui.save_status.text.is_empty(), "successful save clears error")
	var resume_touch_point := game.pause_ui.resume_button.get_global_rect().get_center()
	touch(5, resume_touch_point, true)
	touch(5, resume_touch_point, false)
	await process_frame
	check(not paused and not game.pause_ui.overlay.visible, "another finger resumes while first is held")
	touch(1, movement_point, false)
	check(game.controls.movement == Vector2.ZERO, "no stuck joystick after resume")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(game.settings.storage_path))
	if failures == 0:
		print("VP_TEST_PASS:test_ui_input.gd")
		print("Back notification, Escape, paused layout and independent multi-finger GUI passed.")
	quit(1 if failures else 0)
