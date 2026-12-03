extends SceneTree

class FailedReplace extends GameSettings:
	var staged_path := ""
	func _replace_settings(staged: String, _path: String) -> Error:
		staged_path = staged
		return ERR_CANT_CREATE

class FailedWrite extends GameSettings:
	var staged_path := ""
	func _write_settings(_config: ConfigFile, path: String) -> Error:
		staged_path = path
		var partial := FileAccess.open(path, FileAccess.WRITE)
		if partial:
			partial.store_string("partial")
			partial.close()
		return ERR_FILE_CANT_WRITE

class CorruptWrite extends GameSettings:
	var staged_path := ""
	func _write_settings(_config: ConfigFile, path: String) -> Error:
		staged_path = path
		var wrong := ConfigFile.new()
		wrong.set_value("controls", "look_level", 1)
		wrong.set_value("controls", "invert_vertical", false)
		return wrong.save(path)

var failures := 0
const TEST_PATH := "user://vice-patrol-test-controls.cfg"
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	var settings := GameSettings.new()
	settings.set_look_level(100)
	check(settings.look_level == GameSettings.MAX_LEVEL, "upper clamp")
	settings.set_look_level(-100)
	check(settings.look_level == GameSettings.MIN_LEVEL, "lower clamp")
	settings.set_look_level(4)
	settings.invert_vertical = true
	check(settings.save_settings(TEST_PATH) == OK, "write settings")
	var loaded := GameSettings.new()
	check(loaded.load_settings(TEST_PATH) == OK, "read settings")
	check(loaded.look_level == 4 and loaded.invert_vertical, "settings survive reload")
	settings.set_look_level(5)
	settings.invert_vertical = false
	check(settings.save_settings(TEST_PATH) == OK, "replace existing settings")
	check(loaded.load_settings(TEST_PATH) == OK and loaded.look_level == 5 and not loaded.invert_vertical, "replacement persists new values")
	var bad_replace := FailedReplace.new()
	bad_replace.set_look_level(2)
	bad_replace.invert_vertical = true
	check(bad_replace.save_settings(TEST_PATH) == ERR_CANT_CREATE, "rename failure reported")
	check(not FileAccess.file_exists(bad_replace.staged_path), "rename failure cleans staged file")
	check(loaded.load_settings(TEST_PATH) == OK and loaded.look_level == 5 and not loaded.invert_vertical, "rename failure preserves previous settings")
	var failed_write := FailedWrite.new()
	check(failed_write.save_settings(TEST_PATH) == ERR_FILE_CANT_WRITE, "write failure reported")
	check(not FileAccess.file_exists(failed_write.staged_path), "partial staged write cleaned")
	check(loaded.load_settings(TEST_PATH) == OK and loaded.look_level == 5 and not loaded.invert_vertical, "write failure preserves previous settings")
	var bad_write := CorruptWrite.new()
	bad_write.set_look_level(4)
	bad_write.invert_vertical = true
	check(bad_write.save_settings(TEST_PATH) == ERR_FILE_CORRUPT, "mismatched staged settings rejected")
	check(not FileAccess.file_exists(bad_write.staged_path), "corrupt staged file cleaned")
	check(loaded.load_settings(TEST_PATH) == OK and loaded.look_level == 5 and not loaded.invert_vertical, "corrupt staged settings do not replace previous file")
	var config := ConfigFile.new()
	config.set_value("controls", "look_level", "invalid")
	config.set_value("controls", "invert_vertical", "invalid")
	check(config.save(TEST_PATH) == OK, "write invalid data")
	check(loaded.load_settings(TEST_PATH) == OK, "read invalid data")
	check(loaded.look_level == GameSettings.DEFAULT_LEVEL and not loaded.invert_vertical, "invalid data uses defaults")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	if failures == 0:
		print("VP_TEST_PASS:test_settings.gd")
		print("Mobile control settings tests passed.")
	quit(1 if failures else 0)
