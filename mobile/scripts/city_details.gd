class_name CityDetails
extends Node3D

# Decorative blockout geometry only. The final city needs authored assets, LODs,
# streaming and device profiling. Batching keeps repeated details in few nodes.
const WINDOW := "windows"
const FRAME := "frames"
const TRIM := "trim"
const AWNING := "awnings"
const TRUNK := "trunks"
const LEAF := "leaves"
const LAMP := "lamps"
const LIGHT := "lights"
const KINDS := [WINDOW, FRAME, TRIM, AWNING, TRUNK, LEAF, LAMP, LIGHT]
var transforms: Dictionary = {}
var instance_counts: Dictionary = {}

func _init() -> void:
	name = "CityDetails"
	for kind in KINDS:
		transforms[kind] = []

func _add(kind: String, position: Vector3, size: Vector3, angle: float = 0.0) -> void:
	var basis := Basis(Vector3.UP, angle) * Basis.from_scale(size)
	transforms[kind].append(Transform3D(basis, position))

# sx/sz identify the two road-facing exterior walls of each quarter-block.
func add_building(position: Vector3, height: float, sx: int, sz: int, variant: int) -> void:
	var ground := 0.2
	var floors := int((height - 2.0) / 4.0)
	for floor_index in range(floors):
		var y := ground + 3.3 + floor_index * 4.0
		for offset in [-7.0, 0.0, 7.0]:
			var front_x := Vector3(position.x + sx * 12.04, y, position.z + offset)
			var front_z := Vector3(position.x + offset, y, position.z + sz * 12.04)
			_add(FRAME, front_x, Vector3(0.13, 2.75, 3.25))
			_add(WINDOW, front_x + Vector3(sx * 0.08, 0, 0), Vector3(0.05, 2.42, 2.9))
			_add(FRAME, front_z, Vector3(3.25, 2.75, 0.13))
			_add(WINDOW, front_z + Vector3(0, 0, sz * 0.08), Vector3(2.9, 2.42, 0.05))
		# A continuous floor band creates depth and helps vary the silhouette.
		if floor_index > 0:
			_add(TRIM, Vector3(position.x + sx * 12.12, y - 1.7, position.z), Vector3(0.28, 0.24, 24.0))
			_add(TRIM, Vector3(position.x, y - 1.7, position.z + sz * 12.12), Vector3(24.0, 0.24, 0.28))
	# Awnings on alternating buildings suggest street-level shops.
	if variant % 2 == 0:
		_add(AWNING, Vector3(position.x + sx * 12.8, ground + 2.7, position.z), Vector3(1.6, 0.25, 9.0))
		_add(AWNING, Vector3(position.x, ground + 2.7, position.z + sz * 12.8), Vector3(9.0, 0.25, 1.6))

func add_palm(base: Vector3, variant: int) -> void:
	var height := 6.0 + float(variant % 3) * 0.6
	_add(TRUNK, base + Vector3(0, height / 2.0, 0), Vector3(0.5, height, 0.5))
	# Radial stylized fronds; these are not production foliage.
	for i in range(7):
		var angle := TAU * float(i) / 7.0 + float(variant % 4) * 0.2
		var direction := Vector3(cos(angle), 0, sin(angle))
		_add(LEAF, base + Vector3(0, height, 0) + direction * 1.5, Vector3(3.2, 0.16, 0.65), -angle)

func add_streetlight(base: Vector3, axis_x: bool, side: int) -> void:
	_add(LAMP, base + Vector3(0, 2.9, 0), Vector3(0.18, 5.8, 0.18))
	var direction := Vector3(side, 0, 0) if axis_x else Vector3(0, 0, side)
	var cross_size := Vector3(1.6, 0.16, 0.16) if axis_x else Vector3(0.16, 0.16, 1.6)
	_add(LAMP, base + Vector3(0, 5.75, 0) + direction * 0.7, cross_size)
	_add(LIGHT, base + Vector3(0, 5.65, 0) + direction * 1.4, Vector3(0.45, 0.15, 0.45))

func build_batches() -> void:
	var colors := {
		WINDOW: Color("396572"), FRAME: Color("eee1c9"), TRIM: Color("f4e1c7"),
		AWNING: Color("cc6c69"), TRUNK: Color("8c6a4c"), LEAF: Color("527e59"),
		LAMP: Color("4e6666"), LIGHT: Color("fff0bf")
	}
	var mesh := BoxMesh.new()
	for kind in KINDS:
		var list: Array = transforms[kind]
		instance_counts[kind] = list.size()
		if list.is_empty():
			continue
		var multi := MultiMesh.new()
		multi.transform_format = MultiMesh.TRANSFORM_3D
		multi.mesh = mesh
		multi.instance_count = list.size()
		for i in range(list.size()):
			multi.set_instance_transform(i, list[i])
		var material := StandardMaterial3D.new()
		material.albedo_color = colors[kind]
		material.roughness = 0.35 if kind == WINDOW else 0.85
		var batch := MultiMeshInstance3D.new()
		batch.name = String(kind).capitalize().replace(" ", "")
		batch.multimesh = multi
		batch.material_override = material
		batch.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(batch)
		list.clear()
