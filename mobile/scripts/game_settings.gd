class_name GameSettings
extends RefCounted

const DEFAULT_LEVEL := 3
const MIN_LEVEL := 1
const MAX_LEVEL := 5
const DEFAULT_PATH := "user://controls.cfg"
var look_level := DEFAULT_LEVEL
var invert_vertical := false
var storage_path := DEFAULT_PATH

func sensitivity() -> float:
	return 0.0015 + float(look_level) * 0.0005

func set_look_level(level: int) -> void:
	look_level = clampi(level, MIN_LEVEL, MAX_LEVEL)

func load_settings(path: String = "") -> Error:
	if path.is_empty():
		path = storage_path
	look_level = DEFAULT_LEVEL
	invert_vertical = false
	var config := ConfigFile.new()
	var result := config.load(path)
	if result != OK:
		return result
	var raw_level: Variant = config.get_value("controls", "look_level", DEFAULT_LEVEL)
	var raw_invert: Variant = config.get_value("controls", "invert_vertical", false)
	if typeof(raw_level) == TYPE_INT:
		set_look_level(raw_level)
	if typeof(raw_invert) == TYPE_BOOL:
		invert_vertical = raw_invert
	return OK

func save_settings(path: String = "") -> Error:
	if path.is_empty():
		path = storage_path
	var config := ConfigFile.new()
	config.set_value("controls", "look_level", look_level)
	config.set_value("controls", "invert_vertical", invert_vertical)
	# Save and verify a sibling before replacing the previous file. Android's
	# same-filesystem rename avoids truncating the old settings on write failure.
	var staged := "%s.tmp-%d-%d-%d" % [path, OS.get_process_id(), get_instance_id(), Time.get_ticks_usec()]
	var result := _write_settings(config, staged)
	if result == OK:
		var verify := ConfigFile.new()
		result = verify.load(staged)
		if result == OK and (verify.get_value("controls", "look_level", null) != look_level or verify.get_value("controls", "invert_vertical", null) != invert_vertical):
			result = ERR_FILE_CORRUPT
	if result == OK:
		result = _replace_settings(staged, path)
	if FileAccess.file_exists(staged):
		DirAccess.remove_absolute(staged)
	return result

func _write_settings(config: ConfigFile, path: String) -> Error:
	return config.save(path)

func _replace_settings(staged: String, path: String) -> Error:
	return DirAccess.rename_absolute(staged, path)
