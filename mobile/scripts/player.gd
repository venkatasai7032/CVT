class_name PatrolPlayer
extends CharacterBody3D

const WALK_SPEED := 5.0
const RUN_SPEED := 8.0
const ACCELERATION := 18.0
const GRAVITY := 24.0
var controls: TouchControls
var camera_pivot: Node3D
var animation_player: AnimationPlayer
var active_animation := ""
# One non-sensitive marker per debug Android session, for emulator smoke tests.
var _android_touch_move_reported := false
var _android_touch_stop_reported := false

func _ready() -> void:
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.35
	capsule.height = 1.8
	var collision := CollisionShape3D.new()
	collision.shape = capsule
	collision.position.y = 0.9
	add_child(collision)
	var asset := load("res://assets/characters/multidao_01.glb") as PackedScene
	if asset:
		var model := asset.instantiate() as Node3D
		model.rotation.y = PI
		add_child(model)
		animation_player = _find_animation_player(model)
	else:
		var fallback := MeshInstance3D.new()
		var mesh := CapsuleMesh.new()
		mesh.radius = 0.35
		mesh.height = 1.8
		fallback.mesh = mesh
		fallback.position.y = 0.9
		add_child(fallback)
	_play_animation("parado")

func _find_animation_player(root: Node) -> AnimationPlayer:
	if root is AnimationPlayer:
		return root as AnimationPlayer
	for child in root.get_children():
		var found := _find_animation_player(child)
		if found:
			return found
	return null

func _play_animation(clip: String) -> void:
	if not animation_player or active_animation == clip:
		return
	for name in animation_player.get_animation_list():
		if String(name).get_file().to_lower() == clip:
			var animation := animation_player.get_animation(name)
			animation.loop_mode = Animation.LOOP_LINEAR
			animation_player.play(name, 0.15)
			active_animation = clip
			return

# Touch input is canceled when paused or backgrounded. Clear horizontal
# inertia too, so resuming cannot cause unintended movement without input.
func stop_horizontal_motion() -> void:
	var was_moving := Vector2(velocity.x, velocity.z).length() > 0.12
	velocity.x = 0.0
	velocity.z = 0.0
	if was_moving and not _android_touch_stop_reported and OS.has_feature("android") and OS.is_debug_build():
		_android_touch_stop_reported = true
		print("VP_ANDROID_MOTION_STOPPED")

func _physics_process(delta: float) -> void:
	if not controls or not camera_pivot:
		return
	var input := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	if controls.movement.length() > input.length():
		input = controls.movement
	var direction := camera_pivot.global_basis.x * input.x + camera_pivot.global_basis.z * input.y
	direction.y = 0
	if direction.length() > 1.0:
		direction = direction.normalized()
	var running := controls.sprinting or Input.is_action_pressed("sprint")
	var speed := RUN_SPEED if running else WALK_SPEED
	velocity.x = move_toward(velocity.x, direction.x * speed, ACCELERATION * delta)
	velocity.z = move_toward(velocity.z, direction.z * speed, ACCELERATION * delta)
	if not is_on_floor():
		velocity.y -= GRAVITY * delta
	else:
		velocity.y = 0.0
	move_and_slide()
	if direction.length() > 0.05:
		rotation.y = lerp_angle(rotation.y, atan2(-direction.x, -direction.z), minf(1.0, delta * 12.0))
	# CharacterBody3D can be fully blocked even while input remains held.
	# Animate actual horizontal displacement rather than the requested motion.
	var real_velocity := get_real_velocity()
	var moving := Vector2(real_velocity.x, real_velocity.z).length() > 0.12
	if not _android_touch_move_reported and OS.has_feature("android") and OS.is_debug_build() and moving and controls.movement.length() > 0.15:
		_android_touch_move_reported = true
		print("VP_ANDROID_TOUCH_MOVED")
	_play_animation("correr" if moving and running else "andar" if moving else "parado")
