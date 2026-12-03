extends SceneTree

# This harness is loaded from outside the project, with an empty working dir and
# --main-pack. The game resources it checks must come from the exported PCK.
var failures := 0

func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", message)

func _initialize() -> void:
	call_deferred("run_test")

func run_test() -> void:
	check(ProjectSettings.get_setting("application/config/name", "") == "Vice Patrol", "project settings loaded from pack")
	check(ResourceLoader.exists("res://scenes/main.tscn"), "exported main scene resolves through remap")
	check(ResourceLoader.exists("res://assets/characters/multidao_01.glb"), "exported character resolves through import remap")
	check(not ResourceLoader.exists("res://tests/test_scene.gd"), "project test scripts are excluded from exported pack")
	check(DirAccess.open("res://tests") == null, "project test directory is absent from exported pack")
	var packed := load("res://scenes/main.tscn") as PackedScene
	if packed:
		var game := packed.instantiate()
		root.add_child(game)
		await process_frame
		await process_frame
		var player: Variant = game.get("player")
		var controls: Variant = game.get("controls")
		var pivot: Variant = game.get("pivot")
		check(is_instance_valid(player) and is_instance_valid(controls) and is_instance_valid(pivot), "exported scene starts game, player, controls and camera")
		if is_instance_valid(player):
			check(is_instance_valid(player.get("animation_player")), "exported character has animation player")
		game.queue_free()
	else:
		check(false, "main scene can instantiate")
	if failures == 0:
		print("Exported PCK isolated resource and startup checks passed (not an APK).")
	quit(1 if failures else 0)
