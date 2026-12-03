extends SceneTree

var failures := 0
func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	check(TouchMath.joystick(Vector2.ZERO, 80) == Vector2.ZERO, "neutral joystick")
	check(TouchMath.joystick(Vector2(5, 0), 80) == Vector2.ZERO, "dead zone")
	check(is_equal_approx(TouchMath.joystick(Vector2(160, 0), 80).length(), 1.0), "clamp to disc")
	check(TouchMath.joystick(Vector2(0, -80), 80).y < -0.99, "forward")
	check(TouchMath.joystick(Vector2(10, 10), 0) == Vector2.ZERO, "zero radius")
	var full := Rect2(0, 0, 1280, 720)
	check(TouchMath.clamp_disc_center(Vector2(2, 719), full, 80) == Vector2(80, 640), "joystick visual clamped at edges")
	check(TouchMath.clamp_disc_center(Vector2(250, 350), Rect2(200, 100, 300, 400), 80) == Vector2(280, 350), "joystick respects inset safe area")
	check(TouchMath.clamp_disc_center(Vector2(0, 0), Rect2(10, 20, 40, 60), 80) == Vector2(30, 50), "tiny safe area centers oversized joystick")
	check(MobileSafeArea.map_area(Rect2(), Transform2D.IDENTITY, full) == full, "invalid safe area falls back")
	var scaled := Transform2D(0.0, Vector2(2.0, 2.0), 0.0, Vector2.ZERO)
	var safe := MobileSafeArea.map_area(Rect2(100, 0, 2300, 1440), scaled, full)
	check(safe == Rect2(50, 0, 1150, 720), "screen notch mapped to canvas")
	var letterboxed := Transform2D(0.0, Vector2(1.5, 1.5), 0.0, Vector2(240, 0))
	var through_bars := MobileSafeArea.map_area(Rect2(100, 0, 2300, 1080), letterboxed, full)
	check(through_bars == full, "notch inside letterbox leaves canvas safe")
	var through_content := MobileSafeArea.map_area(Rect2(360, 0, 2040, 1080), letterboxed, full)
	check(through_content == Rect2(80, 0, 1200, 720), "notch past bars maps to canvas")
	var degenerate := Transform2D(0.0, Vector2.ZERO, 0.0, Vector2.ZERO)
	check(MobileSafeArea.map_area(Rect2(1, 1, 5, 5), degenerate, full) == full, "invalid transform falls back")
	if failures == 0:
		print("VP_TEST_PASS:test_input.gd")
		print("Touch math tests passed.")
	quit(1 if failures else 0)
