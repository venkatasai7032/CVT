extends SceneTree

# CI desktop software-renderer smoke only; this is not an Android runtime,
# a visual quality review, or a device-performance benchmark.
func _initialize() -> void:
	if DisplayServer.get_name() == "headless":
		printerr("FAIL: graphical rendering smoke requires a non-headless display")
		quit(1)
		return
	call_deferred("_check_render")

func _check_render() -> void:
	var path := OS.get_environment("VP_RENDER_SCREENSHOT")
	if path.is_empty():
		printerr("FAIL: VP_RENDER_SCREENSHOT must point to a writable PNG path")
		quit(1)
		return
	var scene := load("res://scenes/main.tscn") as PackedScene
	if scene == null:
		printerr("FAIL: main scene did not load")
		quit(1)
		return
	root.add_child(scene.instantiate())
	# Wait for the render thread to actually draw, rather than sampling the
	# freshly allocated texture on the first process callback.
	for i in range(30):
		await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	if image == null or image.is_empty():
		printerr("FAIL: rendered viewport was empty")
		quit(1)
		return
	var width := image.get_width()
	var height := image.get_height()
	if width < 400 or height < 300:
		printerr("FAIL: rendered viewport is unexpectedly small: %dx%d" % [width, height])
		quit(1)
		return
	# Sample the central world, avoiding top labels and bottom touch guides.
	# This catches uniform/blank output, not missing assets or bad composition.
	var colors := {}
	for y in range(int(height * 0.30), int(height * 0.65), 8):
		for x in range(int(width * 0.30), int(width * 0.70), 8):
			var c := image.get_pixel(x, y)
			var key := Vector3i(int(c.r * 31.0), int(c.g * 31.0), int(c.b * 31.0))
			colors[key] = true
	if colors.size() < 8:
		printerr("FAIL: central world image is nearly uniform (%d sampled colors)" % colors.size())
		quit(1)
		return
	if image.save_png(path) != OK:
		printerr("FAIL: failed to save rendered screenshot")
		quit(1)
		return
	# Opt-in low-resolution CI diagnostic for environments unable to retrieve
	# artifacts. This is publicly visible in check annotations; never use it for
	# screenshots containing user data. The full screenshot remains an artifact.
	if OS.get_environment("VP_RENDER_EMIT_THUMB") == "1":
		var thumb := image.duplicate() as Image
		thumb.resize(320, 180, Image.INTERPOLATE_LANCZOS)
		var encoded := Marshalls.raw_to_base64(thumb.save_jpg_to_buffer(0.45))
		var chunk_size := 3500
		var parts := ceili(float(encoded.length()) / chunk_size)
		if parts <= 8:
			for part in range(parts):
				print("::notice::VP_RENDER_THUMB_%d_OF_%d:%s" % [part + 1, parts, encoded.substr(part * chunk_size, chunk_size)])
		else:
			print("::warning::Render thumbnail too large for diagnostic annotations; use the screenshot artifact.")
	print("VP_RENDER_PASS: %dx%d, %d quantized central colors" % [width, height, colors.size()])
	print("::notice::Desktop software-render smoke captured %dx%d, %d quantized central colors; not an Android or visual-quality test." % [width, height, colors.size()])
	quit()
