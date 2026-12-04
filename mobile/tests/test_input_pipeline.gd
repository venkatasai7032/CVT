extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func touch(index: int, pos: Vector2, pressed: bool, canceled: bool = false) -> void:
	var event := InputEventScreenTouch.new()
	event.index = index
	event.position = pos
	event.pressed = pressed
	event.canceled = canceled
	root.push_input(event, true)

func drag(index: int, pos: Vector2, relative: Vector2) -> void:
	var event := InputEventScreenDrag.new()
	event.index = index
	event.position = pos
	event.relative = relative
	root.push_input(event, true)

func run_test() -> void:
	var scene := load("res://scenes/main.tscn") as PackedScene
	if not scene:
		printerr("FAIL: cannot load scene")
		quit(1)
		return
	var game := scene.instantiate() as VicePatrolGame
	root.add_child(game)
	await process_frame
	var controls := game.controls
	var original_safe := controls.safe_rect
	check(is_equal_approx(controls.control_scale(), 1.0), "normal safe area keeps full-size controls")
	# Use synthetic insets to check geometry and input on constrained windows.
	for safe in [Rect2(100, 100, 250, 200), Rect2(100, 100, 140, 140), Rect2(10, 20, 60, 80)]:
		controls.safe_rect = safe
		game.pause_ui.apply_safe_layout(safe)
		var s := controls.control_scale()
		var joy := controls.joystick_guide()
		var run_center := controls.sprint_center()
		var joy_radius := (controls.joystick_radius + controls.JOYSTICK_OUTLINE_MARGIN) * s
		var run_radius := (controls.SPRINT_VISUAL_RADIUS + controls.SPRINT_OUTLINE_MARGIN) * s
		check(joy.x - joy_radius >= safe.position.x - 0.01 and joy.y - joy_radius >= safe.position.y - 0.01 and joy.x + joy_radius <= safe.end.x + 0.01 and joy.y + joy_radius <= safe.end.y + 0.01, "scaled joystick stays inside %s" % safe)
		check(run_center.x - run_radius >= safe.position.x - 0.01 and run_center.y - run_radius >= safe.position.y - 0.01 and run_center.x + run_radius <= safe.end.x + 0.01 and run_center.y + run_radius <= safe.end.y + 0.01, "scaled RUN stays inside %s" % safe)
		check(run_center.x - run_radius >= joy.x + joy_radius, "joystick and RUN visuals do not overlap")
		var run_rect := Rect2(run_center - Vector2.ONE * run_radius, Vector2.ONE * 2.0 * run_radius)
		var joy_rect := Rect2(joy - Vector2.ONE * joy_radius, Vector2.ONE * 2.0 * joy_radius)
		check(not run_rect.intersects(controls.exclusion_rect), "RUN visual does not overlap pause button")
		check(not joy_rect.intersects(controls.exclusion_rect), "joystick visual does not overlap pause button")
		touch(90, run_center, true)
		check(controls.sprinting and controls.sprint_finger == 90, "scaled RUN center accepts touch")
		touch(90, run_center, false)
		check(not controls.sprinting, "scaled RUN releases normally")
		touch(91, joy, true)
		drag(91, joy + Vector2(0, -controls.joystick_radius * s), Vector2(0, -controls.joystick_radius * s))
		check(controls.joystick_finger == 91 and controls.movement.y < -0.99, "scaled joystick reaches full movement")
		touch(92, run_center, true)
		check(controls.sprinting and controls.movement.y < -0.99, "scaled movement and RUN work simultaneously")
		touch(92, run_center, false)
		check(not controls.sprinting and controls.movement.y < -0.99, "scaled RUN release preserves movement")
		touch(91, joy, false)
		check(controls.movement == Vector2.ZERO, "scaled joystick releases normally")
	controls.safe_rect = original_safe
	game.pause_ui.refresh_layout()
	var left := Vector2(120, 400)
	var look_pos := Vector2(850, 350)
	var run_pos := controls.sprint_center()
	var start := game.player.global_position
	var original_yaw := game.pivot.rotation.y
	touch(11, left, true)
	drag(11, left + Vector2(0, -80), Vector2(0, -80))
	touch(12, look_pos, true)
	drag(12, look_pos + Vector2(15, 0), Vector2(15, 0))
	check(not controls._simultaneous_gameplay_look(12, Vector2(15, 0)), "multi-touch marker requires RUN")
	touch(13, run_pos, true)
	check(controls._simultaneous_gameplay_look(12, Vector2(15, 0)), "three distinct active touches satisfy marker predicate")
	check(not controls._simultaneous_gameplay_look(11, Vector2(15, 0)), "joystick drag is not a look marker")
	check(not controls._simultaneous_gameplay_look(12, Vector2.ZERO), "zero-relative look cannot satisfy marker")
	var saved_sprint := controls.sprint_finger
	controls.sprint_finger = controls.joystick_finger
	check(not controls._simultaneous_gameplay_look(12, Vector2(15, 0)), "marker requires distinct touch IDs")
	controls.sprint_finger = saved_sprint
	var saved_movement := controls.movement
	controls.movement = Vector2.ZERO
	check(not controls._simultaneous_gameplay_look(12, Vector2(15, 0)), "stationary joystick cannot satisfy marker")
	controls.movement = saved_movement
	drag(12, look_pos + Vector2(30, 0), Vector2(15, 0))
	for i in range(30):
		await physics_frame
	check(controls.movement.y < -0.9, "joystick reaches scene through Viewport")
	check(game.pivot.rotation.y != original_yaw, "look reaches scene through Viewport")
	check(controls.sprinting, "run finger reaches scene through Viewport")
	# Extra fingers on RUN must not be repurposed to look when the first is held.
	touch(12, look_pos, false)
	var yaw_before_extra_run := game.pivot.rotation.y
	touch(14, run_pos, true)
	drag(14, run_pos + Vector2(30, 0), Vector2(30, 0))
	check(controls.look_finger == -1 and game.pivot.rotation.y == yaw_before_extra_run, "extra RUN finger cannot steer camera")
	touch(14, run_pos, false)
	check(controls.sprinting, "extra RUN finger release does not cancel original")
	check(game.player.global_position.distance_to(start) > 0.2, "touch moves the player")
	check(game.player.active_animation == "correr", "running animation plays")
	touch(11, left, false)
	check(not controls._simultaneous_gameplay_look(12, Vector2(15, 0)), "multi-touch marker requires active movement")
	touch(12, look_pos, false)
	touch(13, run_pos, false)
	await process_frame
	check(controls.movement == Vector2.ZERO and not controls.sprinting, "release clears touches")
	# Exercise the Android-debug observation state on synthetic events. The
	# marker helper is normally called only on Android debug builds.
	touch(50, left, true)
	drag(50, left + Vector2(0, -80), Vector2(0, -80))
	touch(51, look_pos, true)
	touch(52, run_pos, true)
	check(controls._multi_touch_debug_look(51, Vector2(10, 0)) == "VP_ANDROID_MULTI_TOUCH_LOOK_MOVE_RUN", "three active controls start debug observation")
	check(controls._multi_touch_debug_look(51, Vector2(10, 0)).is_empty(), "holding RUN cannot report its release")
	touch(52, run_pos, false)
	check(controls._multi_touch_debug_look(50, Vector2(10, 0)).is_empty(), "wrong finger cannot report surviving look")
	check(controls._multi_touch_debug_look(51, Vector2.ZERO).is_empty(), "zero look cannot report surviving look")
	check(controls._multi_touch_debug_look(51, Vector2(10, 0)) == "VP_ANDROID_MULTI_TOUCH_AFTER_RUN_RELEASE", "look and deflected movement survive RUN release")
	touch(51, look_pos, false)
	check(controls._multi_touch_debug_release(true, false, false) == "VP_ANDROID_MULTI_TOUCH_AFTER_LOOK_RELEASE", "movement survives look release")
	touch(50, left, false)
	check(controls._multi_touch_debug_release(false, true, false) == "VP_ANDROID_MULTI_TOUCH_ALL_RELEASED", "all controls neutral after final release")
	check(controls._multi_touch_debug_release(false, true, false).is_empty(), "completion marker emitted only once")
	controls._multi_touch_debug_release(false, false, true)
	check(controls._android_multi_touch_stage == 4, "cancel after completion cannot restart marker sequence")
	controls._android_multi_touch_stage = 1
	controls._multi_touch_debug_release(false, true, false)
	check(controls._android_multi_touch_stage == 0, "early movement release invalidates observation")
	controls._android_multi_touch_stage = 2
	check(controls._multi_touch_debug_release(true, false, true).is_empty() and controls._android_multi_touch_stage == 0, "canceled touch resets observation")
	controls._android_multi_touch_stage = 2
	controls.reset_touches()
	check(controls._android_multi_touch_stage == 0, "lifecycle reset invalidates staged observation")
	# Pause while three fingers are owned, then feed their stale drags through
	# Viewport after resuming. On desktop, invoke the debug observer explicitly.
	touch(53, left, true)
	drag(53, left + Vector2(0, -80), Vector2(0, -80))
	touch(54, look_pos, true)
	touch(55, run_pos, true)
	check(controls._debug_capture_pause_held(), "pause observer requires all three active controls")
	game.player.velocity = Vector3(3, 0, 4)
	game.pause_ui.pause_game()
	check(paused and controls._debug_pause_controls_clear(), "pause clears three owned fingers")
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() < 0.001, "multi-touch pause clears horizontal inertia")
	game.pause_ui.resume_game()
	controls._debug_pause_resumed = true
	var paused_yaw := game.pivot.rotation.y
	drag(53, left + Vector2(0, -100), Vector2(0, -20))
	check(not controls._debug_observe_stale_drag(53), "one stale pointer alone cannot complete observation")
	drag(54, look_pos + Vector2(25, 0), Vector2(25, 0))
	check(controls._debug_observe_stale_drag(54), "both stale pointer drags observed after resume")
	check(game.pivot.rotation.y == paused_yaw and controls._debug_pause_controls_clear(), "stale drags cannot steer or move after pause")
	check(not controls._debug_observe_stale_drag(54), "stale drag marker is one-shot")
	touch(53, left, false)
	touch(54, look_pos, false)
	touch(55, run_pos, false)
	check(not controls._debug_capture_pause_held(), "pause observer refuses missing controls")
	var edge := Vector2(2, 719)
	touch(15, edge, true)
	check(controls.joystick_draw_origin() == Vector2(81, 639), "joystick visual stays within safe area")
	check(controls.movement == Vector2.ZERO, "clamped visual does not shift logical origin")
	drag(15, edge + Vector2(80, 0), Vector2(80, 0))
	check(controls.movement.x > 0.99, "edge touch still measures drag from the actual finger start")
	check(controls.joystick_draw_offset().length() <= controls.joystick_radius - controls.JOYSTICK_KNOB_RADIUS, "joystick knob stays inside the ring")
	touch(15, edge, false)
	check(controls.movement == Vector2.ZERO, "edge joystick release clears movement")
	# Pause while actually walking, then resume with no touch. Residual horizontal
	# velocity previously made the character slide after resume.
	touch(20, left, true)
	drag(20, left + Vector2(0, -80), Vector2(0, -80))
	for i in range(20):
		await physics_frame
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() > 1.0, "player has momentum before pause")
	game.pause_ui.pause_game()
	var pause_position := game.player.global_position
	game.pause_ui.resume_game()
	touch(20, left, false)
	for i in range(10):
		await physics_frame
	var delta := game.player.global_position - pause_position
	check(Vector2(delta.x, delta.z).length() < 0.001, "resume without fresh input does not drift horizontally")
	# An OS-canceled movement touch is not an intentional release: stop its
	# inertia immediately, preserve vertical speed and independent fingers.
	touch(30, left, true)
	drag(30, left + Vector2(0, -80), Vector2(0, -80))
	touch(31, look_pos, true)
	touch(32, run_pos, true)
	for i in range(20):
		await physics_frame
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() > 1.0, "player moving before touch cancellation")
	# Cancellation of another finger must not stop or release the joystick.
	touch(32, run_pos, false, true)
	check(controls.joystick_finger == 30 and controls.movement.y < -0.99 and Vector2(game.player.velocity.x, game.player.velocity.z).length() > 1.0, "canceling run preserves moving joystick and momentum")
	touch(32, run_pos, true)
	game.player.velocity.y = 2.5
	var yaw_before_cancel := game.pivot.rotation.y
	touch(30, left, false, true)
	check(controls.joystick_finger == -1 and controls.movement == Vector2.ZERO, "canceled joystick clears movement")
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() < 0.001 and is_equal_approx(game.player.velocity.y, 2.5), "canceled joystick stops horizontal inertia only")
	check(controls.look_finger == 31 and controls.sprint_finger == 32 and controls.sprinting, "canceling joystick preserves look and run fingers")
	drag(30, left + Vector2(0, -80), Vector2(0, -20))
	check(controls.movement == Vector2.ZERO, "stale joystick drag after cancellation is ignored")
	drag(31, look_pos + Vector2(15, 0), Vector2(15, 0))
	check(game.pivot.rotation.y != yaw_before_cancel, "independent look remains active")
	touch(31, look_pos, false, true)
	touch(32, run_pos, false, true)
	check(controls.look_finger == -1 and controls.sprint_finger == -1 and not controls.sprinting, "canceled look and run clear their own ownership")
	game.player.velocity.y = 0.0
	touch(33, left, true)
	drag(33, left + Vector2(0, -80), Vector2(0, -80))
	check(controls.movement.y < -0.99, "fresh joystick works after cancellation")
	for i in range(20):
		await physics_frame
	var speed_before_release := Vector2(game.player.velocity.x, game.player.velocity.z).length()
	touch(33, left, false)
	check(speed_before_release > 1.0 and is_equal_approx(Vector2(game.player.velocity.x, game.player.velocity.z).length(), speed_before_release), "normal lift retains usual deceleration")
	# A resized PAUSE button changes the exclusion and adaptive touch layout
	# even when viewport and safe-area dimensions stay unchanged.
	game.pause_ui.refresh_layout()
	touch(40, left, true)
	drag(40, left + Vector2(0, -80), Vector2(0, -80))
	touch(41, look_pos, true)
	touch(42, controls.sprint_center(), true)
	for i in range(20):
		await physics_frame
	check(controls.joystick_finger == 40 and controls.look_finger == 41 and controls.sprinting, "three active touches before pause-button resize")
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() > 1.0, "moving before pause-button resize")
	game.pause_ui.refresh_layout()
	check(controls.joystick_finger == 40 and controls.look_finger == 41 and controls.sprinting, "identical exclusion preserves active touches")
	game.player.velocity.y = 2.5
	var exclusion_before := controls.exclusion_rect
	game.pause_ui.pause_button.size += Vector2(25, 20)
	game.pause_ui.refresh_layout()
	check(controls.exclusion_rect != exclusion_before, "pause-button resize changes exclusion geometry")
	check(controls.joystick_finger == -1 and controls.look_finger == -1 and controls.sprint_finger == -1 and controls.movement == Vector2.ZERO and not controls.sprinting, "changed exclusion cancels active gameplay touches")
	check(Vector2(game.player.velocity.x, game.player.velocity.z).length() < 0.001 and is_equal_approx(game.player.velocity.y, 2.5), "changed exclusion clears horizontal inertia only")
	var yaw_after_resize := game.pivot.rotation.y
	drag(40, left + Vector2(0, -80), Vector2(0, -20))
	drag(41, look_pos + Vector2(25, 0), Vector2(25, 0))
	touch(40, left, false)
	touch(41, look_pos, false)
	touch(42, controls.sprint_center(), false)
	check(controls.movement == Vector2.ZERO and game.pivot.rotation.y == yaw_after_resize and not controls.sprinting, "stale gameplay events stay inactive after exclusion change")
	touch(43, left, true)
	drag(43, left + Vector2(0, -80), Vector2(0, -80))
	check(controls.movement.y < -0.99, "fresh touch works after exclusion change")
	touch(43, left, false)
	# With no owned touches, exclusion updates should not stop keyboard/coast
	# velocity merely because the pause button was resized.
	game.player.velocity = Vector3(3.0, 2.0, 4.0)
	game.pause_ui.pause_button.size += Vector2(5, 5)
	game.pause_ui.refresh_layout()
	check(game.player.velocity == Vector3(3.0, 2.0, 4.0), "exclusion change without active touch preserves velocity")
	game.player.velocity = Vector3.ZERO
	if failures == 0:
		print("VP_TEST_PASS:test_input_pipeline.gd")
		print("SceneTree multi-touch input pipeline passed.")
	quit(1 if failures else 0)
