extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func run_test() -> void:
	var details := CityDetails.new()
	var center := Vector3(26, 10.2, 26)
	details.add_building(center, 20.0, -1, -1, 2)
	check(details.transforms[CityDetails.WINDOW].size() == 24, "six windows on each of four floors")
	check(details.transforms[CityDetails.FRAME].size() == 24, "window frames match windows")
	check(details.transforms[CityDetails.TRIM].size() == 6, "floor bands on both street faces")
	check(details.transforms[CityDetails.AWNING].size() == 2, "alternating building has two awnings")
	for transform: Transform3D in details.transforms[CityDetails.WINDOW]:
		var p := transform.origin
		check(p.y > 0.2 and p.y < 20.2, "window stays within building height")
		check(p.x < 14.0 or p.z < 14.0, "window faces the adjacent roads")
	details.add_palm(Vector3(13, 0.2, 20), 0)
	details.add_streetlight(Vector3(12.5, 0.2, 60), true, -1)
	check(details.transforms[CityDetails.LEAF].size() == 7, "palm has seven fronds")
	check(details.transforms[CityDetails.LAMP].size() == 2, "streetlight has pole and arm")
	var another := CityDetails.new()
	another.add_building(center, 20.0, -1, -1, 2)
	check(details.transforms[CityDetails.WINDOW] == another.transforms[CityDetails.WINDOW], "facades deterministic")
	another.free()
	root.add_child(details)
	details.build_batches()
	check(details.get_child_count() == CityDetails.KINDS.size(), "one visual batch per material")
	check(details.instance_counts[CityDetails.WINDOW] == 24, "batch records expected window count")
	check(details.transforms[CityDetails.WINDOW].is_empty(), "staging arrays released after batching")
	var city := CityBlockout.new()
	root.add_child(city)
	check(city.crosswalk_count == 7 * 7 * 4 * 7, "four seven-stripe crossings at every junction")
	check(city.crosswalks.is_empty(), "crosswalk staging data released")
	check(city.detail_chunks.size() == 9, "city details split into nine spatial chunks")
	var totals := {CityDetails.TRUNK: 0, CityDetails.LIGHT: 0, CityDetails.WINDOW: 0}
	for chunk: CityDetails in city.detail_chunks.values():
		check(chunk.get_child_count() <= CityDetails.KINDS.size(), "each chunk has bounded material batches")
		for kind in totals:
			totals[kind] += chunk.instance_counts[kind]
	check(totals[CityDetails.TRUNK] == 72, "two palms per city block")
	check(totals[CityDetails.LIGHT] == 72, "two streetlights per city block")
	check(totals[CityDetails.WINDOW] > 1000, "all building facades are populated")
	if failures == 0:
		print("VP_TEST_PASS:test_city_details.gd")
		print("City detail geometry and batching tests passed.")
	quit(1 if failures else 0)
