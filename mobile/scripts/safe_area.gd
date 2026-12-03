class_name MobileSafeArea
extends RefCounted

# Input is in window pixels; canvas_to_window is Godot's actual viewport stretch
# transform, including letterboxing. Rectangles outside the canvas are clipped.
static func map_area(safe: Rect2, canvas_to_window: Transform2D, canvas_bounds: Rect2) -> Rect2:
	if safe.size.x <= 0 or safe.size.y <= 0 or absf(canvas_to_window.determinant()) < 0.000001:
		return canvas_bounds
	var mapped := (canvas_to_window.affine_inverse() * safe).intersection(canvas_bounds)
	return mapped if mapped.size.x > 0 and mapped.size.y > 0 else canvas_bounds

static func current(viewport: Viewport) -> Rect2:
	var bounds := viewport.get_visible_rect()
	# Desktop windows do not generally occupy the whole display.
	if not OS.has_feature("mobile"):
		return bounds
	var safe := Rect2(DisplayServer.get_display_safe_area())
	safe.position -= Vector2(DisplayServer.window_get_position())
	return map_area(safe, viewport.get_screen_transform(), bounds)
