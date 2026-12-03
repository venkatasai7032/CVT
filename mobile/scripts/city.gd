class_name CityBlockout
extends Node3D

# Temporary mobile-engine blockout; this is not final art or a streamed world.
const GRID := 80.0
var road_material := _material(Color("454b4b"))
var sidewalk_material := _material(Color("c5ae9b"))
var ground_material := _material(Color("bfa88e"))
var line_material := _material(Color("e5ca83"))
var crosswalk_material := _material(Color("e8e2d5"))
var colors := [Color("dcb8a6"), Color("b9c9bd"), Color("e9d3b5"), Color("c99da0"), Color("a6b5be")]
var wall_materials: Array[StandardMaterial3D] = []
var building_mesh := BoxMesh.new()
var road_markings: Array[Transform3D] = []
var crosswalks: Array[Transform3D] = []
var crosswalk_count := 0
var detail_chunks: Dictionary = {}

static func _material(color: Color) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.roughness = 0.9
	return mat

func _ready() -> void:
	for color in colors:
		wall_materials.append(_material(color))
	box(Vector3(560, 1, 560), Vector3(0, -0.5, 0), ground_material, true)
	# Interconnected parallel roads create a larger grid rather than a single corridor.
	for i in range(-3, 4):
		var axis := i * GRID
		box(Vector3(20, 0.04, 560), Vector3(axis, 0.03, 0), road_material, false)
		box(Vector3(560, 0.05, 20), Vector3(0, 0.05, axis), road_material, false)
		for segment in range(-23, 24):
			var n := segment * 12.0
			# Leave a clear crossing at each intersection.
			if absf(fposmod(n + GRID / 2.0, GRID) - GRID / 2.0) > 12.0:
				road_markings.append(Transform3D(Basis.IDENTITY.scaled(Vector3(0.13, 0.02, 5)), Vector3(axis, 0.07, n)))
				road_markings.append(Transform3D(Basis.IDENTITY.scaled(Vector3(5, 0.02, 0.13)), Vector3(n, 0.08, axis)))
	# Four zebra crossings per junction, inset from corners onto each road.
	for ix in range(-3, 4):
		for iz in range(-3, 4):
			for side in [-1, 1]:
				for stripe in range(-3, 4):
					var offset := float(stripe) * 2.4
					var junction := Vector3(ix * GRID, 0.10, iz * GRID)
					crosswalks.append(Transform3D(Basis.IDENTITY.scaled(Vector3(2, 0.02, 1.25)), junction + Vector3(side * 15.0, 0, offset)))
					crosswalks.append(Transform3D(Basis.IDENTITY.scaled(Vector3(1.25, 0.02, 2)), junction + Vector3(offset, 0, side * 15.0)))
	crosswalk_count = crosswalks.size()
	_batch_markings(road_markings, line_material, "RoadCenterLines")
	_batch_markings(crosswalks, crosswalk_material, "Crosswalks")
	for gx in range(-3, 3):
		for gz in range(-3, 3):
			var chunk_id := Vector2i((gx + 3) / 2, (gz + 3) / 2)
			if not detail_chunks.has(chunk_id):
				var chunk := CityDetails.new()
				chunk.name = "DetailChunk_%d_%d" % [chunk_id.x, chunk_id.y]
				detail_chunks[chunk_id] = chunk
				add_child(chunk)
			_build_block(Vector3((gx + 0.5) * GRID, 0, (gz + 0.5) * GRID), gx, gz, detail_chunks[chunk_id])
	for chunk in detail_chunks.values():
		chunk.build_batches()
	# Explicit outer walls stop the player from falling beyond the blockout.
	for side in [-1, 1]:
		box(Vector3(2, 8, 560), Vector3(side * 279, 4, 0), ground_material, true)
		box(Vector3(560, 8, 2), Vector3(0, 4, side * 279), ground_material, true)

func _batch_markings(markings: Array[Transform3D], material: Material, batch_name: String) -> void:
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = building_mesh
	multi.instance_count = markings.size()
	for i in range(markings.size()):
		multi.set_instance_transform(i, markings[i])
	var visual := MultiMeshInstance3D.new()
	visual.name = batch_name
	visual.multimesh = multi
	visual.material_override = material
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(visual)
	markings.clear()

func _build_block(center: Vector3, gx: int, gz: int, details: CityDetails) -> void:
	box(Vector3(58, 0.18, 58), center + Vector3(0, 0.09, 0), sidewalk_material, false)
	for sx in [-1, 1]:
		for sz in [-1, 1]:
			var index: int = absi(gx * 17 + gz * 13 + sx * 3 + sz)
			var height := 12.0 + float(index % 5) * 4.0
			var position := center + Vector3(sx * 14.0, height / 2.0 + 0.2, sz * 14.0)
			box(Vector3(24, height, 24), position, wall_materials[index % wall_materials.size()], true)
			box(Vector3(24.7, 0.6, 24.7), Vector3(position.x, height + 0.5, position.z), sidewalk_material, false)
			details.add_building(position, height, sx, sz, index)
	# Keep decoration on sidewalk edges, away from the road and building walls.
	for side in [-1, 1]:
		details.add_palm(center + Vector3(side * 27.0, 0.2, -20.0), absi(gx * 7 + gz * 11 + side))
		details.add_streetlight(center + Vector3(side * 27.5, 0.2, 20.0), true, side)

func box(dimensions: Vector3, at: Vector3, material: Material, solid: bool) -> void:
	var root: Node3D = StaticBody3D.new() if solid else Node3D.new()
	root.position = at
	add_child(root)
	var visual := MeshInstance3D.new()
	visual.mesh = building_mesh
	visual.scale = dimensions
	visual.material_override = material
	# Disable shadows for small markings; major buildings can cast shadows.
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if solid else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(visual)
	if solid:
		var shape := BoxShape3D.new()
		shape.size = dimensions
		var collider := CollisionShape3D.new()
		collider.shape = shape
		root.add_child(collider)
