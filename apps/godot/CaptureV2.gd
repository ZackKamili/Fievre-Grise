extends Node
## Export local d'un instant du rejeu, sans connexion ni inférence.
const Game := preload("res://pixel/PixelGame.gd")


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 2:
		get_tree().quit(2)
		return
	var items: Variant = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	if not items is Array or items.is_empty():
		get_tree().quit(2)
		return
	if DisplayServer.get_name() != "headless":
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		get_tree().root.size = Vector2i(1600, 900)
	get_tree().root.content_scale_factor = 1.0
	Session.set_process(false)
	for item in items:
		var route := str(item.route)
		if route not in ["fast", "deliberative", "openjev_fallback"]:
			get_tree().quit(2)
			return
		var frame: Dictionary = item.frame
		var id := str(item.agent)
		var decision: Dictionary = frame.agents[id].decision
		var proof: Dictionary = decision.preuve
		if proof.route != route:
			get_tree().quit(2)
			return
		frame["mode"] = "replay"
		frame["paused"] = true
		frame["allowed"] = []
		Session.frame = frame
		Session.online = true
		var game := Game.new()
		add_child(game)
		game.set_process(false)
		game.prepare_focus(id)
		for i in range(5):
			await get_tree().process_frame
		if DisplayServer.get_name() != "headless":
			await RenderingServer.frame_post_draw
			var image := get_viewport().get_texture().get_image()
			if image.save_png(args[1].path_join(route + ".png")) != OK:
				get_tree().quit(3)
				return
		print("Rejeu : ", id, " / ", route, " / ", decision.tick)
		game.queue_free()
		await get_tree().process_frame
	get_tree().quit()
