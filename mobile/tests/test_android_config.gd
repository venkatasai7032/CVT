extends SceneTree

# Config checks are not an APK export or a substitute for device validation.
var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	check(ProjectSettings.get_setting("rendering/textures/vram_compression/import_etc2_astc", false), "mobile texture import is enabled for Android exports from x86")
	check(ProjectSettings.get_setting("display/window/handheld/orientation", -1) == DisplayServer.SCREEN_SENSOR_LANDSCAPE, "sensor-landscape orientation")
	check(not ProjectSettings.get_setting("application/config/quit_on_go_back", true), "Android Back does not automatically quit")
	check(not ProjectSettings.get_setting("input_devices/pointing/emulate_mouse_from_touch", true), "direct multi-touch GUI does not emulate mouse")
	var icon_path: String = ProjectSettings.get_setting("application/config/icon", "")
	check(icon_path == "res://assets/branding/app-icon.png", "application icon is configured")
	var icon := Image.new()
	var icon_result := icon.load(icon_path) if not icon_path.is_empty() else ERR_FILE_NOT_FOUND
	check(icon_result == OK, "application icon source decodes for Android exporter")
	if icon_result == OK:
		check(icon.get_width() >= 512 and icon.get_width() == icon.get_height(), "application icon is square and at least 512 pixels")
	var presets := ConfigFile.new()
	var result := presets.load("res://export_presets.cfg")
	check(result == OK, "export preset loads")
	if result == OK:
		check(presets.get_value("preset.0", "name", "") == "Android Debug", "debug preset name")
		check(presets.get_value("preset.0", "platform", "") == "Android", "Android preset platform")
		check(presets.get_value("preset.0", "exclude_filter", "") == "tests/*", "test scripts excluded from Android exports")
		check(not presets.get_value("preset.0.options", "gradle_build/use_gradle_build", true), "uses standard export template")
		check(presets.get_value("preset.0.options", "architectures/arm64-v8a", false), "ARM64 architecture enabled")
		check(presets.get_value("preset.0.options", "architectures/x86_64", false), "x86_64 emulator architecture enabled")
		check(not presets.get_value("preset.0.options", "permissions/internet", true), "debug preset does not request internet permission")
		check(presets.get_value("preset.0.options", "package/unique_name", "") == "org.vicepatrol.mobile", "provisional application ID")
	if failures == 0:
		print("VP_TEST_PASS:test_android_config.gd")
		print("Android export configuration checks passed (no APK exported).")
	quit(1 if failures else 0)
