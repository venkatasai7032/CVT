class_name MobileTouchButton
extends Button

# Godot's built-in mouse emulation only follows one finger. Handle native touch
# directly so pause/resume/settings remain usable while another finger is down.
var touch_index := -1
var touch_inside := false

func _clear_touch() -> void:
	if touch_index != -1 or touch_inside:
		touch_index = -1
		touch_inside = false
		queue_redraw()

# Cancel only this button's native-touch ownership without emitting pressed.
func cancel_touch() -> void:
	_clear_touch()

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_APPLICATION_PAUSED:
		_clear_touch()
	elif what == NOTIFICATION_VISIBILITY_CHANGED and not is_visible_in_tree():
		_clear_touch()

func _gui_input(event: InputEvent) -> void:
	if disabled:
		_clear_touch()
		return
	if event is InputEventScreenDrag:
		var drag := event as InputEventScreenDrag
		if drag.index == touch_index:
			touch_inside = Rect2(Vector2.ZERO, size).has_point(drag.position)
			queue_redraw()
			accept_event()
		return
	if not event is InputEventScreenTouch:
		return
	var touch := event as InputEventScreenTouch
	if touch.pressed:
		if touch_index == -1:
			touch_index = touch.index
			touch_inside = true
			queue_redraw()
	elif touch.index == touch_index:
		var activate := not touch.canceled and Rect2(Vector2.ZERO, size).has_point(touch.position) and is_visible_in_tree()
		_clear_touch()
		if activate:
			if toggle_mode:
				button_pressed = not button_pressed
			pressed.emit()
	accept_event()

func _draw() -> void:
	# Native touch doesn't trigger BaseButton's mouse press style; show a subtle
	# overlay while held inside. It is cleared on release, focus loss, or hiding.
	if touch_index != -1 and touch_inside and not disabled:
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.75, 0.90, 1.0, 0.22), true)
