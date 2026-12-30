extends PanelContainer
## Synthèse de la dernière preuve disponible, sans aucun calcul métier.

const UiTheme := preload("res://game/UiTheme.gd")
const PixelTheme := preload("res://pixel/PixelTheme.gd")
var route_title: Label
var action_label: Label
var metadata: Label
var verdict_label: Label
var scores: VBoxContainer
var last_key := ""


func _ready() -> void:
	add_theme_stylebox_override("panel", PixelTheme.box(Color("0d1c23"), UiTheme.LINE, 12, false))
	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation", 4)
	add_child(body)
	route_title = UiTheme.label("", 15, UiTheme.ACCENT)
	body.add_child(route_title)
	action_label = UiTheme.label("", 24, UiTheme.TEXT)
	action_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.add_child(action_label)
	metadata = UiTheme.label("", 14, UiTheme.MUTED)
	metadata.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.add_child(metadata)
	scores = VBoxContainer.new()
	scores.add_theme_constant_override("separation", 4)
	body.add_child(scores)
	verdict_label = UiTheme.label("", 14, UiTheme.ACCENT)
	body.add_child(verdict_label)
	visible = false


func refresh(agent: Dictionary, actions: Dictionary) -> void:
	var previous: Variant = agent.get("decision")
	var value: Variant = previous.get("preuve", {}) if previous is Dictionary else {}
	var proof: Dictionary = value if value is Dictionary else {}
	var route := str(proof.get("route", ""))
	visible = route in ["fast", "deliberative", "openjev_fallback"]
	if not visible:
		last_key = ""
		return
	var key := str(previous.get("tick")) + JSON.stringify(proof)
	if key == last_key:
		return
	last_key = key
	var color: Color = {"fast": UiTheme.ACCENT, "deliberative": UiTheme.WARM, "openjev_fallback": Color("ff927a")}[route]
	var timing: Dictionary = proof.get("latences", {})
	var duration := "  ·  %.2f s" % (float(timing.total_ms) / 1000.0) if timing.get("total_ms") != null else ""
	route_title.text = str({"fast": "RÉFLEXE", "deliberative": "DÉLIBÉRATION", "openjev_fallback": "REPLI OPENJEV"}[route]) + duration.replace(".", ",")
	route_title.add_theme_color_override("font_color", color)
	var action := str(previous.get("action", ""))
	var caption_action := str(actions.get(action, action))
	action_label.text = caption_action.left(1).to_upper() + caption_action.substr(1)
	var metrics: Dictionary = proof.get("complexite", {})
	var tick := int(previous.get("tick", 0))
	var model_line := "OpenJEV seul · 0 appel LLM" if proof.get("llm_appele") == false else "LLM sollicité · OpenJEV"
	if route == "deliberative":
		model_line = "%s propose · OpenJEV classe" % Session.decider_label(str(proof.get("modele", "LLM")))
	metadata.text = "%s\nDécision · %s" % [model_line, UiTheme.clock_text(tick)]
	if metrics.has("score") and metrics.has("threshold"):
		metadata.text += "\nComplexité %d   ·   Seuil %d" % [int(metrics.score), int(metrics.threshold)]
	if proof.get("verdict") == "accepte":
		verdict_label.text = "✓  Action validée par Python"
		verdict_label.add_theme_color_override("font_color", UiTheme.ACCENT)
	else:
		verdict_label.text = "Action non confirmée par le validateur"
		verdict_label.add_theme_color_override("font_color", UiTheme.WARM)
	for child in scores.get_children():
		scores.remove_child(child)
		child.queue_free()
	if route != "deliberative":
		return
	var probabilities: Dictionary = proof.get("scores", {})
	var chosen := str(proof.get("proposition_retenue", ""))
	for proposal in proof.get("propositions", []):
		var id := str(proposal.get("id", ""))
		if not probabilities.has(id):
			continue
		var probability := float(probabilities[id])
		var line := HBoxContainer.new()
		var code := str(proposal.get("action", ""))
		var caption := UiTheme.label(id + "  " + str(actions.get(code, code)), 14, color if id == chosen else UiTheme.MUTED)
		caption.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		caption.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		line.add_child(caption)
		line.add_child(UiTheme.label(("%.2f %%" % (probability * 100.0)).replace(".", ","), 14, color if id == chosen else UiTheme.TEXT))
		scores.add_child(line)
		var bar := ProgressBar.new()
		bar.show_percentage = false
		bar.custom_minimum_size.y = 5
		bar.value = clampf(probability * 100.0, 0.0, 100.0)
		bar.add_theme_stylebox_override("background", UiTheme.box(UiTheme.LINE, 2, Color.TRANSPARENT, 0))
		bar.add_theme_stylebox_override("fill", UiTheme.box(color if id == chosen else UiTheme.MUTED, 2, Color.TRANSPARENT, 0))
		scores.add_child(bar)
