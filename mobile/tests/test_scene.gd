extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func find_albedo_texture(node: Node) -> Texture2D:
	if node is MeshInstance3D:
		var instance := node as MeshInstance3D
		if instance.mesh:
			for surface in range(instance.mesh.get_surface_count()):
				var material := instance.get_active_material(surface) as BaseMaterial3D
				if material:
					var texture := material.get_texture(BaseMaterial3D.TEXTURE_ALBEDO)
					if texture:
						return texture
	for child in node.get_children():
		var found := find_albedo_texture(child)
		if found:
			return found
	return null

func run_test() -> void:
	var scene := load("res://scenes/main.tscn") as PackedScene
	if not scene:
		printerr("FAIL: cannot load scene")
		quit(1)
		return
	var game := scene.instantiate() as VicePatrolGame
	root.add_child(game)
	await process_frame
	if not game.player or not game.controls or not game.pivot:
		printerr("FAIL: required scene nodes missing")
		quit(1)
		return
	check(game.player.animation_player != null, "character GLB includes an animation player")
	# Fresh headless GLB imports can log a dummy-renderer texture lookup error.
	# Independently check actual decoded albedo data, including known pixels,
	# so accepting that specific importer message cannot mask a missing texture.
	var albedo := find_albedo_texture(game.player)
	check(albedo != null, "character material has an albedo texture")
	if albedo:
		var image := albedo.get_image()
		check(image != null, "character albedo texture decodes")
		if image:
			check(image.get_size() == Vector2i(256, 512), "character albedo has expected dimensions")
			if image.get_size() == Vector2i(256, 512):
				check(image.get_pixel(0, 0).is_equal_approx(Color8(43, 31, 22, 255)), "character albedo first sample preserved")
				check(image.get_pixel(128, 256).is_equal_approx(Color8(236, 194, 154, 255)), "character albedo middle sample preserved")
				check(image.get_pixel(64, 128).is_equal_approx(Color8(46, 105, 157, 255)), "character albedo blue sample preserved")
	check(game.player.active_animation == "parado", "idle animation plays")
	var controls := game.controls as TouchControls
	# Simulate two independent touch fingers and verify release on app pause.
	var move := InputEventScreenTouch.new()
	move.index = 1
	move.position = Vector2(100, 300)
	move.pressed = true
	controls._input(move)
	var drag := InputEventScreenDrag.new()
	drag.index = 1
	drag.position = Vector2(100, 220)
	controls._input(drag)
	check(controls.movement.y < -0.9, "left joystick moves forward")
	var run := InputEventScreenTouch.new()
	run.index = 2
	run.position = controls.sprint_center()
	run.pressed = true
	controls._input(run)
	check(controls.sprinting, "independent run finger")
	var look := InputEventScreenTouch.new()
	look.index = 3
	look.position = controls.safe_rect.get_center() + Vector2(100, 0)
	look.pressed = true
	controls._input(look)
	var old_yaw: float = game.pivot.rotation.y
	var look_drag := InputEventScreenDrag.new()
	look_drag.index = 3
	look_drag.position = look.position + Vector2(20, 0)
	look_drag.relative = Vector2(20, 0)
	controls._input(look_drag)
	check(game.pivot.rotation.y != old_yaw and controls.sprinting and controls.movement.y < -0.9, "independent look finger")
	controls.notification(Node.NOTIFICATION_APPLICATION_PAUSED)
	check(controls.movement == Vector2.ZERO and not controls.sprinting, "app pause clears touches")
	game.player.velocity = Vector3(5.0, -2.0, -3.0)
	game.pause_ui.pause_game()
	check(game.player.velocity == Vector3(0.0, -2.0, 0.0), "pause clears horizontal inertia while preserving vertical velocity")
	check(paused and game.pause_ui.overlay.visible, "manual pause opens overlay")
	game.pause_ui.resume_game()
	check(not paused and not game.pause_ui.overlay.visible, "resume clears pause")
	game.player.velocity = Vector3(-3.0, -1.0, 4.0)
	game.pause_ui.notification(Node.NOTIFICATION_APPLICATION_PAUSED)
	check(game.player.velocity == Vector3(0.0, -1.0, 0.0), "application pause clears horizontal inertia")
	check(paused and game.pause_ui.overlay.visible, "app pause shows overlay")
	game.pause_ui.resume_game()
	game.player.velocity = Vector3(2.0, -3.0, 1.0)
	game.pause_ui.notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
	check(paused and game.player.velocity == Vector3(0.0, -3.0, 0.0), "focus loss pauses and clears horizontal inertia")
	game.pause_ui.resume_game()
	var before: Vector3 = game.player.global_position
	Input.action_press("move_forward")
	for i in range(30):
		await physics_frame
	Input.action_release("move_forward")
	check(game.player.global_position.distance_to(before) > 0.2, "keyboard moves character")
	check(game.player.active_animation == "andar", "walking animation plays")
	check(game.player.is_on_floor(), "player lands on the ground")
	game.pause_ui.pause_game()
	var paused_position := game.player.global_position
	Input.action_press("move_forward")
	for i in range(10):
		await physics_frame
	Input.action_release("move_forward")
	check(game.player.global_position.distance_to(paused_position) < 0.001, "paused game does not move player")
	game.pause_ui.resume_game()
	# Approach the west wall of the first block's south-west building.
	game.pivot.rotation.y = 0.0 # push directly into the wall, without a sideways component
	game.player.global_position = Vector3(11.0, 0.2, 26.0)
	game.player.velocity = Vector3.ZERO
	Input.action_press("move_right")
	for i in range(120):
		await physics_frame
	check(game.player.global_position.x <= 13.7, "building collision blocks walking")
	check(game.player.active_animation == "parado", "fully blocked player does not walk in place")
	Input.action_press("sprint")
	for i in range(10):
		await physics_frame
	check(game.player.active_animation == "parado", "sprinting into wall remains idle")
	Input.action_press("move_forward")
	for i in range(20):
		await physics_frame
	check(game.player.active_animation == "correr", "sprinting along a wall plays run animation")
	Input.action_release("sprint")
	for i in range(10):
		await physics_frame
	check(game.player.active_animation == "andar", "walking along a wall plays walk animation")
	Input.action_release("move_forward")
	Input.action_release("move_right")
	if failures == 0:
		print("VP_TEST_PASS:test_scene.gd")
		print("Native scene, GLB, multi-touch and movement tests passed.")
	quit(1 if failures else 0)
