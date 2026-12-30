extends Node
## Plans de démonstration issus d'un rejeu. Aucun appel aux modèles.
const Game := preload("res://pixel/PixelGame.gd")
const ThemeUI := preload("res://game/UiTheme.gd")
const PixelTheme := preload("res://pixel/PixelTheme.gd")

var game: Game
var clock: Label


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 1:
		get_tree().quit(2)
		return
	var plan: Variant = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	if not plan is Dictionary or plan.get("frames", []).is_empty():
		get_tree().quit(2)
		return
	if DisplayServer.get_name() != "headless":
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		get_tree().root.size = Vector2i(1600, 900)
	get_tree().root.content_scale_factor = 1.0
	Session.set_process(false)
	var frames: Array = plan.frames
	var focus := str(plan.get("agent", ""))
	var wide := focus.is_empty()
	var timeline := bool(plan.get("timeline", false))
	var first: Dictionary = frames[0]
	_set_session(first)
	game = Game.new()
	add_child(game)
	game.rig.input_enabled = false
	game.set_process(false)
	if wide:
		game.hud.hide()
		game.overlay.hide()
		game.cards.hide()
		_add_slate()
		game.rig.home.zoom *= 0.91
		game.rig.reset_view(true)
		game.town.set_icons(false)
	var hold := maxi(1, int(plan.get("hold", 8)))
	for frame in frames:
		_set_session(frame)
		if not is_same(frame, first):
			game._on_frame(frame)
		# Éclairage fixe sur les 14 jours accélérés pour éviter le scintillement.
		game.town.set_hour(12.0 if timeline else float(int(frame.tick) % 24))
		if wide:
			game.town.select("")
			if timeline or is_same(frame, first):
				game.town.settle_for_export()
			var stamp := ThemeUI.clock_text(int(frame.tick))
			if int(frame.tick) == 336:
				stamp = "14 jours simulés"
			clock.text = "%s  ·  %d habitants  ·  S %d  E %d  I %d  R %d" % [
				stamp, frame.agents.size(),
				int(frame.curve.back().S), int(frame.curve.back().E),
				int(frame.curve.back().I), int(frame.curve.back().R)]
		else:
			game.prepare_focus(focus)
		for i in range(hold):
			if not wide:
				game.rig.goal_zoom = 1.65 + 0.25 * smoothstep(0.0, float(hold), float(i))
			elif not timeline and not is_same(frame, frames.back()):
				game.town.set_hour(fmod(float(frame.tick) + float(i) / hold, 24.0))
			await get_tree().process_frame
	print("Plan terminé · ", frames.size(), " trames du rejeu")
	get_tree().quit()


func _set_session(frame: Dictionary) -> void:
	frame["mode"] = "replay"
	frame["paused"] = true
	# Le dernier état reste visible, sans fenêtre modale de fin.
	frame["finished"] = false
	frame["allowed"] = []
	Session.frame = frame
	Session.online = true


func _add_slate() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 10
	add_child(layer)
	var box := PanelContainer.new()
	box.position = Vector2(24, 22)
	box.add_theme_stylebox_override("panel", PixelTheme.box(Color("0b171d", 0.93), ThemeUI.LINE, 18))
	layer.add_child(box)
	var column := VBoxContainer.new()
	box.add_child(column)
	column.add_child(ThemeUI.label("CORVALE   /   REJEU ACCÉLÉRÉ", 19, ThemeUI.ACCENT))
	clock = ThemeUI.label("", 20, ThemeUI.TEXT)
	column.add_child(clock)
