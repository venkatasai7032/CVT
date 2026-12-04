extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func tap(index: int, point: Vector2) -> void:
	for down in [true, false]:
		var event := InputEventScreenTouch.new()
		event.index = index
		event.position = point
		event.pressed = down
		root.push_input(event, true)

func run_test() -> void:
	root.size = Vector2i(1280, 720)
	var game := (load("res://scenes/main.tscn") as PackedScene).instantiate() as VicePatrolGame
	game.settings.storage_path = "user://vice-patrol-frame-ui-test.cfg"
	root.add_child(game)
	await process_frame
	await process_frame
	check(not game.frame_monitor_enabled and not game.frame_monitor_label.visible, "monitor starts disabled")
	game.pause_ui.pause_game()
	await process_frame
	await process_frame
	if OS.is_debug_build():
		var toggle := game.pause_ui.monitor_toggle
		check(toggle != null, "debug menu has frame monitor toggle")
		if toggle:
			tap(1, toggle.get_global_rect().get_center())
			check(game.frame_monitor_enabled and toggle.button_pressed, "touch enables frame monitor")
			check(game.frame_monitor.summary().count == 0, "enabling starts an empty sample")
			check(not game._android_frame_monitor_reported, "enabling resets sampled-frame readiness")
			game.pause_ui.resume_game()
			for i in range(12):
				await process_frame
			check(game.frame_monitor_label.visible and game.frame_monitor.summary().count > 0, "active gameplay records frame intervals")
			game.frame_monitor_next_update = 0
			await process_frame
			check("MAIN last" in game.frame_monitor_label.text and "SESSION" in game.frame_monitor_label.text, "overlay distinguishes rolling and session aggregates")
			check(game._android_frame_monitor_reported, "active gameplay marks monitor readiness")
			game.pause_ui.pause_game()
			var count: int = game.frame_monitor.summary().count
			var session_count: int = game.frame_monitor.session_summary().count
			await create_timer(0.1, true).timeout
			check(game.frame_monitor.summary().count == count and game.frame_monitor.session_summary().count == session_count, "paused frames not recorded")
			game.pause_ui.resume_game()
			await process_frame
			check(game.frame_monitor.summary().count == count, "first frame after resume excludes paused interval")
			game.pause_ui.pause_game()
			await process_frame
			tap(2, toggle.get_global_rect().get_center())
			check(not game.frame_monitor_enabled and not game.frame_monitor_label.visible, "touch disables overlay")
			check(not game._android_frame_monitor_reported, "disabling clears monitor readiness")
			check(game.frame_monitor.summary().count == 0 and game.frame_monitor.session_summary().count == 0, "disabling clears rolling and session samples")
	else:
		check(game.pause_ui.monitor_toggle == null, "release build omits debug toggle")
	game.pause_ui.resume_game()
	DirAccess.remove_absolute(ProjectSettings.globalize_path(game.settings.storage_path))
	if failures == 0:
		print("VP_TEST_PASS:test_frame_monitor_ui.gd")
		print("Frame monitor UI and lifecycle tests passed (synthetic inputs).")
	quit(1 if failures else 0)
