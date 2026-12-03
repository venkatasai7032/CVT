extends SceneTree

# Exercise Viewport's non-local input transform, as used for window events.
# These are synthetic inputs on a headless desktop, not Android device input.
var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func touch(index: int, logical: Vector2, down: bool) -> void:
	var event := InputEventScreenTouch.new()
	event.index = index
	event.position = root.get_screen_transform() * logical
	event.pressed = down
	root.push_input(event, false)

func drag(index: int, logical: Vector2, relative: Vector2) -> void:
	var event := InputEventScreenDrag.new()
	event.index = index
	var transform := root.get_screen_transform()
	event.position = transform * logical
	event.relative = transform.basis_xform(relative)
	root.push_input(event, false)

func run_test() -> void:
	root.size = Vector2i(1280, 720)
	var game := (load("res://scenes/main.tscn") as PackedScene).instantiate() as VicePatrolGame
	var test_path := "user://vice-patrol-window-settings-test.cfg"
	DirAccess.remove_absolute(ProjectSettings.globalize_path(test_path))
	game.settings.storage_path = test_path
	root.add_child(game)
	await process_frame
	for window_size in [Vector2i(1280, 720), Vector2i(1920, 1080), Vector2i(1600, 720), Vector2i(960, 720)]:
		root.size = window_size
		await process_frame
		await process_frame
		var transform := root.get_screen_transform()
		check(transform.determinant() > 0.0, "window transform is invertible %s" % window_size)
		var move := Vector2(120, 400)
		var look := Vector2(850, 350)
		var run := game.controls.sprint_center()
		var yaw := game.pivot.rotation.y
		touch(1, move, true)
		drag(1, move + Vector2(0, -80), Vector2(0, -80))
		touch(2, look, true)
		drag(2, look + Vector2(20, 0), Vector2(20, 0))
		touch(3, run, true)
		check(game.controls.movement.y < -0.99, "physical-coordinate joystick %s" % window_size)
		check(is_equal_approx(game.pivot.rotation.y, yaw - 20.0 * game.settings.sensitivity()), "look sensitivity is independent of window scaling %s" % window_size)
		check(game.controls.sprinting, "physical-coordinate RUN %s" % window_size)
		var pause_point := game.pause_ui.pause_button.get_global_rect().get_center()
		touch(4, pause_point, true)
		touch(4, pause_point, false)
		check(paused and game.controls.joystick_finger == -1 and not game.controls.sprinting, "physical-coordinate pause clears touches %s" % window_size)
		var resume_point := game.pause_ui.resume_button.get_global_rect().get_center()
		touch(5, resume_point, true)
		touch(5, resume_point, false)
		check(not paused, "physical-coordinate resume %s" % window_size)
		touch(1, move, false)
		touch(2, look, false)
		touch(3, run, false)
		check(game.controls.movement == Vector2.ZERO and game.controls.look_finger == -1, "no stale fingers after resume %s" % window_size)
		# Raw coordinates in a letterbox bar map outside the logical safe area.
		if transform.origin.x > 0.0 or transform.origin.y > 0.0:
			var bar_event := InputEventScreenTouch.new()
			bar_event.index = 6
			bar_event.pressed = true
			bar_event.position = Vector2(1, window_size.y / 2.0) if transform.origin.x > 0.0 else Vector2(window_size.x / 2.0, 1)
			root.push_input(bar_event, false)
			check(game.controls.joystick_finger == -1 and game.controls.look_finger == -1 and not game.controls.sprinting, "letterbox touch ignored %s" % window_size)
			bar_event.pressed = false
			root.push_input(bar_event, false)
	# Rotate/resize while moving: cancel the active touch and horizontal inertia
	# without changing vertical velocity. Old drags/releases must stay inert.
	root.size = Vector2i(1280, 720)
	await process_frame
	await process_frame
	var held_move := Vector2(120, 400)
	touch(60, held_move, true)
	drag(60, held_move + Vector2(0, -80), Vector2(0, -80))
	touch(62, Vector2(850, 350), true)
	touch(63, game.controls.sprint_center(), true)
	check(game.controls.look_finger == 62 and game.controls.sprinting, "look and sprint held before resize")
	for i in range(20):
		await physics_frame
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() > 1.0, "player moving before resize")
	var old_vertical: float = game.player.velocity.y
	root.size = Vector2i(1600, 720)
	await process_frame
	await process_frame
	check(game.controls.joystick_finger == -1 and game.controls.look_finger == -1 and game.controls.sprint_finger == -1 and game.controls.movement == Vector2.ZERO and not game.controls.sprinting, "resize clears all held controls")
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() < 0.001 and is_equal_approx(game.player.velocity.y, old_vertical), "resize clears only horizontal inertia")
	var stopped_at: Vector3 = game.player.global_position
	var yaw_after_resize := game.pivot.rotation.y
	drag(60, held_move + Vector2(0, -100), Vector2(0, -20))
	drag(62, Vector2(890, 350), Vector2(40, 0))
	touch(60, held_move, false)
	touch(62, Vector2(890, 350), false)
	touch(63, game.controls.sprint_center(), false)
	check(game.pivot.rotation.y == yaw_after_resize and not game.controls.sprinting, "stale look and sprint events do nothing")
	for i in range(10):
		await physics_frame
	var displacement := game.player.global_position - stopped_at
	check(Vector2(displacement.x, displacement.z).length() < 0.001, "no horizontal drift or stale drag after resize")
	# A new touch works once the new geometry is available.
	touch(61, held_move, true)
	drag(61, held_move + Vector2(0, -80), Vector2(0, -80))
	check(game.controls.movement.y < -0.99, "fresh touch works after resize")
	touch(61, held_move, false)
	# The canvas can keep identical logical dimensions while the window stretch
	# transform changes. A held GUI button still must be canceled on resize.
	root.size = Vector2i(1280, 720)
	await process_frame
	await process_frame
	game.pause_ui.pause_game()
	await process_frame
	var button := game.pause_ui.invert_toggle
	var before := game.settings.invert_vertical
	var point := button.get_global_rect().get_center()
	touch(51, point, true)
	check(button.touch_index == 51, "window resize test captures button")
	root.size = Vector2i(960, 720)
	await process_frame
	await process_frame
	check(button.touch_index == -1, "window resize cancels button even with unchanged canvas geometry")
	touch(51, button.get_global_rect().get_center(), false)
	check(game.settings.invert_vertical == before, "window resize release does not toggle")
	game.pause_ui.resume_game()
	DirAccess.remove_absolute(ProjectSettings.globalize_path(test_path))
	if failures == 0:
		print("VP_TEST_PASS:test_window_input.gd")
		print("Window-coordinate multitouch and letterbox tests passed.")
	quit(1 if failures else 0)
