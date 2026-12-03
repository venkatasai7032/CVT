class_name TouchMath
extends RefCounted

# Clamp a joystick drag to a unit disc and apply a small dead zone.
static func joystick(delta: Vector2, radius: float, deadzone: float = 0.12) -> Vector2:
	if radius <= 0.0:
		return Vector2.ZERO
	deadzone = clampf(deadzone, 0.0, 0.99)
	var value := delta / radius
	var magnitude := value.length()
	if magnitude <= deadzone:
		return Vector2.ZERO
	return value.normalized() * minf((magnitude - deadzone) / (1.0 - deadzone), 1.0)

# Keep the visual joystick disc inside a safe area without shifting the
# logical drag origin. On very small rectangles, center it on that axis.
static func clamp_disc_center(point: Vector2, bounds: Rect2, radius: float) -> Vector2:
	var r := maxf(radius, 0.0)
	var result := point
	for axis in [0, 1]:
		var low := bounds.position[axis] + r
		var high := bounds.end[axis] - r
		result[axis] = clampf(point[axis], low, high) if low <= high else bounds.get_center()[axis]
	return result
