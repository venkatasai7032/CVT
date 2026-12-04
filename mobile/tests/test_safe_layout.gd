extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func send_touch(index: int, point: Vector2, down: bool) -> void:
	var event := InputEventScreenTouch.new()
	event.index = index
	event.position = point
	event.pressed = down
	root.push_input(event, true)

func press_touch(index: int, point: Vector2) -> void:
	send_touch(index, point, true)
	send_touch(index, point, false)

func within(inner: Rect2, outer: Rect2) -> bool:
	return inner.position.x >= outer.position.x - 0.01 and inner.position.y >= outer.position.y - 0.01 and inner.end.x <= outer.end.x + 0.01 and inner.end.y <= outer.end.y + 0.01

func run_test() -> void:
	check(TouchControls.format_safe_area_marker(Rect2(1.4, 2.6, 1277.2, 655.5)) == "VP_ANDROID_SAFE_AREA 1 3 1277 656", "safe-area marker is bounded integer canvas geometry")
	check(PauseUI.format_debug_layout(Rect2(1, 2, 100, 50), Rect2(10, 20, 200, 60)) == "VP_ANDROID_PAUSE_LAYOUT MONITOR 1 2 100 50 RESUME 10 20 200 60", "pause layout marker exposes only bounded control geometry")
	root.size = Vector2i(1280, 720)
	var game := (load("res://scenes/main.tscn") as PackedScene).instantiate() as VicePatrolGame
	var test_path := "user://vice-patrol-layout-settings-test.cfg"
	DirAccess.remove_absolute(ProjectSettings.globalize_path(test_path))
	game.settings.storage_path = test_path
	root.add_child(game)
	await process_frame
	await process_frame
	# A held pause button must not activate after the button moves.
	var pause_touch := game.pause_ui.pause_button as MobileTouchButton
	send_touch(50, pause_touch.get_global_rect().get_center(), true)
	check(pause_touch.touch_index == 50, "pause touch captured")
	game.pause_ui.apply_safe_layout(Rect2(100, 50, 1000, 600))
	check(pause_touch.touch_index == -1, "pause touch canceled on relayout")
	send_touch(50, pause_touch.get_global_rect().get_center(), false)
	check(not paused, "old pause touch release cannot pause after relayout")
	game.pause_ui.refresh_layout()
	# The panel's real height is theme dependent, not a hard-coded 290 pixels.
	game.pause_ui.pause_game()
	await process_frame
	await process_frame
	var bounds := root.get_visible_rect()
	var panel_rect := game.pause_ui.panel.get_global_rect()
	check(panel_rect.get_center().distance_to(bounds.get_center()) < 0.1, "pause panel centers using its actual size")
	check(within(panel_rect, bounds), "pause panel fits viewport")
	# A held finger must not activate a button that moved under it during an
	# orientation/safe-area layout change. Identical relayouts must not cancel.
	var toggle := game.pause_ui.invert_toggle
	var before := game.settings.invert_vertical
	var toggle_point := toggle.get_global_rect().get_center()
	send_touch(40, toggle_point, true)
	check(toggle.touch_index == 40, "touch captured before layout change")
	game.pause_ui.apply_safe_layout(bounds)
	check(toggle.touch_index == 40, "unchanged layout preserves held touch")
	game.pause_ui.apply_safe_layout(Rect2(200, 80, 850, 560))
	check(toggle.touch_index == -1, "changed layout cancels held button")
	var moved_point := toggle.get_global_rect().get_center()
	send_touch(40, moved_point, false)
	check(game.settings.invert_vertical == before, "release after layout change does not toggle setting")
	press_touch(41, moved_point)
	check(game.settings.invert_vertical != before, "fresh touch works after layout change")
	# A panel can reflow its children without changing the computed minimum.
	var before_reflow := game.settings.invert_vertical
	send_touch(46, toggle.get_global_rect().get_center(), true)
	game.pause_ui.panel.resized.emit()
	check(toggle.touch_index == -1, "container resize notification cancels held touch")
	send_touch(46, toggle.get_global_rect().get_center(), false)
	check(game.settings.invert_vertical == before_reflow, "reflow release does not toggle")
	# A size-only panel change also cancels simultaneous touches on two controls.
	var increase := game.pause_ui.sensitivity_label.get_parent().get_child(2) as MobileTouchButton
	var resume := game.pause_ui.resume_button as MobileTouchButton
	var level := game.settings.look_level
	send_touch(42, increase.get_global_rect().get_center(), true)
	send_touch(43, resume.get_global_rect().get_center(), true)
	check(increase.touch_index == 42 and resume.touch_index == 43, "two buttons own separate fingers")
	game.pause_ui.panel.custom_minimum_size = Vector2(400, 420)
	game.pause_ui.apply_safe_layout(Rect2(200, 80, 850, 560))
	check(increase.touch_index == -1 and resume.touch_index == -1, "panel resize cancels both touches")
	send_touch(42, increase.get_global_rect().get_center(), false)
	send_touch(43, resume.get_global_rect().get_center(), false)
	check(paused and game.settings.look_level == level, "stale resize releases neither change setting nor resume")
	press_touch(44, increase.get_global_rect().get_center())
	check(game.settings.look_level == mini(level + 1, GameSettings.MAX_LEVEL), "fresh sensitivity touch works after resize")
	press_touch(45, resume.get_global_rect().get_center())
	check(not paused, "fresh resume touch works after resize")
	game.pause_ui.panel.custom_minimum_size = Vector2(320, 0)
	game.pause_ui.refresh_layout()
	# Simulate insets and a cramped safe region in logical canvas coordinates.
	for safe in [Rect2(120, 50, 1000, 600), Rect2(200, 100, 250, 200), Rect2(10, 10, 90, 70)]:
		game.pause_ui.apply_safe_layout(safe)
		var pause_rect := game.pause_ui.pause_button.get_global_rect()
		panel_rect = game.pause_ui.panel.get_global_rect()
		check(within(pause_rect, safe), "pause button fits simulated safe area %s" % safe)
		check(within(panel_rect, safe), "pause panel fits simulated safe area %s" % safe)
		check(panel_rect.get_center().distance_to(safe.get_center()) < 0.1, "pause panel centered in safe area")
		check(game.controls.exclusion_rect.is_equal_approx(pause_rect), "touch exclusion matches scaled pause button")
		press_touch(20, pause_rect.get_center())
		check(paused, "scaled pause button receives touch")
		var resume_rect := game.pause_ui.resume_button.get_global_rect()
		check(within(resume_rect, safe), "scaled resume fits simulated safe area")
		press_touch(21, resume_rect.get_center())
		check(not paused, "scaled resume button receives touch")
	# The non-interactive title, hints and debug telemetry must not spill into
	# a cutout or cover PAUSE on narrow safe areas. These are geometry tests,
	# not proof of readability on physical screens.
	game._set_frame_monitor(true)
	game.frame_monitor_label.text = "MAIN last 600: 60.0fps p95 16.7ms max 40.0ms\nSESSION 120s / 7200: 60.0fps >33.3ms 4 max 50.0ms"
	for safe in [Rect2(0, 0, 1280, 720), Rect2(120, 50, 1000, 600), Rect2(20, 30, 500, 200), Rect2(200, 100, 250, 200), Rect2(10, 10, 90, 70)]:
		game.controls.safe_rect = safe
		game.pause_ui.apply_safe_layout(safe)
		game._layout_ui(safe)
		var pause_rect := game.pause_ui.pause_button.get_global_rect()
		var scale := game.controls.control_scale()
		var joy_radius := (game.controls.joystick_radius + game.controls.JOYSTICK_OUTLINE_MARGIN) * scale
		var run_radius := (game.controls.SPRINT_VISUAL_RADIUS + game.controls.SPRINT_OUTLINE_MARGIN) * scale
		var joy_rect := Rect2(game.controls.joystick_guide() - Vector2.ONE * joy_radius, Vector2.ONE * joy_radius * 2.0)
		var run_rect := Rect2(game.controls.sprint_center() - Vector2.ONE * run_radius, Vector2.ONE * run_radius * 2.0)
		var shown: Array[Control] = []
		for label in [game.title, game.hint, game.frame_monitor_label]:
			check(label.mouse_filter == Control.MOUSE_FILTER_IGNORE, "HUD label cannot intercept touch")
			if label.visible:
				var rect: Rect2 = label.get_global_rect()
				check(within(rect, safe), "HUD label fits safe region %s: %s" % [safe, rect])
				check(not rect.intersects(pause_rect), "HUD label does not cover pause %s" % safe)
				check(not rect.intersects(joy_rect) and not rect.intersects(run_rect), "HUD label does not cover idle touch guides %s" % safe)
				for other in shown:
					check(not rect.intersects(other.get_global_rect()), "HUD labels do not overlap %s" % safe)
				shown.append(label)
		if safe.size.x >= 1000.0:
			check(game.title.visible and game.hint.visible and game.frame_monitor_label.visible, "normal region keeps HUD labels visible")
			check(game.frame_monitor_label.size.y >= game.hint.size.y * 1.5, "two-line monitor reserves enough vertical space")
		if safe.size.x < 150.0:
			check(not game.title.visible and not game.hint.visible and not game.frame_monitor_label.visible, "extreme region hides labels when they cannot fit")
	game._set_frame_monitor(false)
	game.controls.refresh_layout()
	game.pause_ui.refresh_layout()
	game._layout_ui()
	# Restore real layout and ensure later menu size changes update centering.
	game.pause_ui.panel.custom_minimum_size = Vector2(400, 420)
	game.pause_ui.refresh_layout()
	game.pause_ui.pause_game()
	await process_frame
	await process_frame
	panel_rect = game.pause_ui.panel.get_global_rect()
	check(panel_rect.get_center().distance_to(bounds.get_center()) < 0.1, "panel remains centered after size change")
	# Model a screen-transform change with no resize or safe-rect change while
	# paused. The saved prior transform represents the old window geometry.
	# A release delivered before the next frame must not activate an old press.
	var transform_button := game.pause_ui.invert_toggle
	var transform_point := transform_button.get_global_rect().get_center()
	var old_invert := game.settings.invert_vertical
	send_touch(70, transform_point, true)
	check(transform_button.touch_index == 70, "paused transform test captures touch")
	var stale_transform := root.get_screen_transform()
	stale_transform.origin += Vector2(5, 0)
	game.controls._screen_transform = stale_transform
	send_touch(70, transform_point, false)
	check(game.settings.invert_vertical == old_invert and transform_button.touch_index == -1, "paused transform change before release cancels activation")
	check(game.controls._screen_transform == root.get_screen_transform(), "paused input refreshes stored screen transform")
	# The no-input path also clears a held button on the next paused frame.
	send_touch(71, transform_point, true)
	check(transform_button.touch_index == 71, "fresh paused touch captured")
	game.controls._screen_transform = stale_transform
	await process_frame
	await process_frame
	check(transform_button.touch_index == -1 and game.controls._screen_transform == root.get_screen_transform(), "paused frame proactively cancels stale transform touch")
	send_touch(71, transform_point, false)
	check(game.settings.invert_vertical == old_invert, "proactively canceled touch cannot toggle")
	press_touch(72, transform_point)
	check(game.settings.invert_vertical != old_invert, "new touch works after paused transform refresh")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(test_path))
	if failures == 0:
		print("VP_TEST_PASS:test_safe_layout.gd")
		print("Pause safe-area layout and scaled touch tests passed.")
	quit(1 if failures else 0)
