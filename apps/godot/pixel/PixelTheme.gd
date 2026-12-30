extends RefCounted
## Interface de supervision Corvale V2. Les décors conservent la police pixel.

const UiTheme := preload("res://game/UiTheme.gd")
const PixelAssets := preload("res://pixel/PixelAssets.gd")

const BORDER := Color("304750")
const PANEL := Color("12232b")
const PANEL_SOFT := Color("192f38")
const BUTTON := Color("203842")
const BUTTON_HOVER := Color("2a4b55")
const BUTTON_PRESSED := Color("244f49")
const ACCENT := Color("ffce79")
const TEXT := Color("f3f4ed")


static func box(color: Color, border := BORDER, padding := 12, shadow := true) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = color
	style.set_corner_radius_all(10)
	style.set_border_width_all(1)
	style.border_color = border
	if shadow:
		style.shadow_color = Color(0, 0, 0, 0.45)
		style.shadow_offset = Vector2(0, 3)
		style.shadow_size = 5
	style.content_margin_left = padding
	style.content_margin_right = padding
	style.content_margin_top = padding * 0.6
	style.content_margin_bottom = padding * 0.6
	return style


## Panneaux modernes : la carte reste en pixel art.
static func frame(padding := 14) -> StyleBox:
	return box(Color(PANEL, 0.97), BORDER, padding)


static var font_cache: Font = null


## Police pixel générée pour le jeu ; les lettres accentuées absentes de l'atlas
## retombent sur la police par défaut.
static func font() -> Font:
	if font_cache != null:
		return font_cache
	var path := "res://pixel/assets/police/corvale_pixel.ttf"
	var full := ProjectSettings.globalize_path(path)
	if FileAccess.file_exists(full):
		var file := FontFile.new()
		file.data = FileAccess.get_file_as_bytes(full)
		file.antialiasing = TextServer.FONT_ANTIALIASING_NONE
		file.hinting = TextServer.HINTING_NONE
		file.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		file.fallbacks = [ThemeDB.fallback_font]
		font_cache = file
	return font_cache


static func make() -> Theme:
	var theme := UiTheme.make()
	theme.default_font_size = 16
	for kind in ["Button", "OptionButton", "CheckButton", "MenuButton"]:
		theme.set_stylebox("normal", kind, box(BUTTON, BORDER, 12, false))
		theme.set_stylebox("hover", kind, box(BUTTON_HOVER, ACCENT, 12, false))
		theme.set_stylebox("pressed", kind, box(BUTTON_PRESSED, Color("80e6ca"), 12, false))
		theme.set_stylebox("focus", kind, box(Color(0, 0, 0, 0), ACCENT, 14, false))
		theme.set_stylebox("disabled", kind, box(Color("12232b"), Color("304750"), 14, false))
		theme.set_color("font_color", kind, TEXT)
		theme.set_color("font_hover_color", kind, Color.WHITE)
	theme.set_stylebox("panel", "Panel", box(Color(PANEL, 0.96), BORDER, 12))
	theme.set_stylebox("panel", "PanelContainer", frame())
	theme.set_stylebox("panel", "TabContainer", box(PANEL_SOFT, BORDER, 16))
	theme.set_stylebox("normal", "LineEdit", box(Color("304750"), Color("2a4b55"), 10, false))
	return theme
