extends SceneTree

# Physics checks only: no renderer or Android device is involved.
var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func run_test() -> void:
	var game := (load("res://scenes/main.tscn") as PackedScene).instantiate() as VicePatrolGame
	game.settings.storage_path = "user://vice-patrol-camera-test.cfg"
	root.add_child(game)
	for i in range(20):
		await physics_frame
	var arm := game.arm
	var initial_yaw := game.pivot.rotation.y
	var initial_pitch := arm.rotation.x
	var sensitivity := game.settings.sensitivity()
	game._look(Vector2(20, 10))
	check(is_equal_approx(game.pivot.rotation.y, initial_yaw - 20.0 * sensitivity), "camera look controls yaw")
	check(is_equal_approx(arm.rotation.x, initial_pitch - 10.0 * sensitivity), "camera look controls pitch")
	game._look(Vector2(0, 100000))
	check(is_equal_approx(arm.rotation.x, -1.05), "camera pitch clamps upward")
	game._look(Vector2(0, -100000))
	check(is_equal_approx(arm.rotation.x, 0.2), "camera pitch clamps downward")
	game.settings.invert_vertical = true
	arm.rotation.x = -0.25
	game._look(Vector2(0, 10))
	check(is_equal_approx(arm.rotation.x, -0.25 + 10.0 * sensitivity), "vertical inversion reverses pitch")
	game.pivot.rotation.y = 0.0
	arm.rotation.x = -0.25
	for i in range(5):
		await physics_frame
	check(arm != null and arm.get_child_count() > 0, "camera arm initialized")
	if not arm:
		quit(1)
		return
	check(arm.get_hit_length() > 6.0, "unobstructed camera reaches full arm length")
	var wall := StaticBody3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(8.0, 6.0, 0.5)
	var collider := CollisionShape3D.new()
	collider.shape = shape
	wall.add_child(collider)
	wall.position = Vector3(0, 3, 3)
	game.add_child(wall)
	for i in range(8):
		await physics_frame
	var shortened := arm.get_hit_length()
	check(shortened > 0.05 and shortened < 3.0, "wall shortens camera arm before obstacle")
	var camera := arm.get_child(0) as Camera3D
	check(camera != null and camera.global_position.z < 3.0, "camera remains on player side of wall")
	wall.queue_free()
	for i in range(8):
		await physics_frame
	check(arm.get_hit_length() > 6.0, "camera extends after obstacle removed")
	if failures == 0:
		print("VP_TEST_PASS:test_camera_collision.gd")
		print("Spring-arm obstacle and recovery physics tests passed (no rendering/device test).")
	quit(1 if failures else 0)
