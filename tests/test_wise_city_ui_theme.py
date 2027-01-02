"""Shared WISE CITY RP visual identity contracts for in-game UI."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEME = (ROOT / "scripts/ui/wise_city_ui_theme.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")

PANELS = (
    "faction_finance_panel.gd",
    "document_wallet_dashboard.gd",
    "faction_recruitment_panel.gd",
    "faction_roster_panel.gd",
    "faction_test_panel.gd",
    "gameplay_systems_panel.gd",
    "luxury_real_estate_dashboard.gd",
    "property_furniture_touch_studio.gd",
)


def test_brand_identity_and_faction_palette_are_explicit_and_distinct():
    assert 'label.text = "WISE CITY RP   •   مدينة الحكمة   |   " + faction_title' in THEME
    expected = {
        "police": "#438BFF",
        "army": "#59A875",
        "republican_guard": "#D4AF37",
        "ems": "#EF6672",
        "gang": "#E58A3A",
        "admin": "#A78BFA",
        "civilian": "#E7EDF5",
    }
    for faction, color in expected.items():
        assert f'"{faction}"' in THEME
        assert color in THEME


def test_buttons_have_distinct_normal_hover_pressed_disabled_and_semantic_states():
    for state in ("normal", "hover", "pressed", "disabled"):
        assert f'add_theme_stylebox_override("{state}"' in THEME
    assert 'caption.contains("رفض")' in THEME
    assert 'caption.contains("قبول")' in THEME
    assert 'Color("#542D38")' in THEME
    assert 'add_theme_stylebox_override("focus"' in THEME


def test_shared_theme_styles_panels_inputs_progress_and_brand_bar():
    for token in (
        "_panel_style", "_style_button", "_style_input", "_style_progress",
        "WiseCityBrandBar", "WiseCityBrandLabel", "_style_tab_bar", "tab_selected", "font_selected_color", "shadow_size = 7",
        "set_corner_radius_all(14)", "add_brand_header: bool = false",
    ):
        assert token in THEME


def test_all_existing_major_game_panels_use_the_shared_brand_theme():
    for filename in PANELS:
        source = (ROOT / "scripts/ui" / filename).read_text(encoding="utf-8")
        assert 'preload("res://scripts/ui/wise_city_ui_theme.gd")' in source, filename
        assert "UI_THEME.apply(self" in source, filename
        assert "true)" in source[source.index("UI_THEME.apply(self"):source.index("UI_THEME.apply(self") + 180], filename


def test_main_game_controller_themes_runtime_controls_and_inherits_faction_accent():
    assert "get_tree().node_added.connect(_on_wise_city_ui_node_added)" in MAIN
    assert 'call_deferred("_apply_wise_city_ui_theme", node)' in MAIN
    assert 'ancestor.has_meta("wise_city_faction_id")' in MAIN
    assert "The branded root already styles its complete subtree." in MAIN
    assert 'UI_THEME.apply(node, "", true)' in MAIN


def test_recruitment_contract_and_dialog_buttons_follow_the_selected_faction():
    recruitment = (ROOT / "scripts/ui/faction_recruitment_panel.gd").read_text(encoding="utf-8")
    assert 'UI_THEME.apply(self, faction_id, true)' in recruitment
    assert 'UI_THEME.apply(contract_dialog.get_ok_button(), faction_id)' in recruitment
    assert 'UI_THEME.apply(contract_dialog.get_cancel_button(), faction_id)' in recruitment


def test_data_views_sliders_and_scrollbars_use_the_shared_faction_palette():
    for token in (
        "_style_item_list", "_style_tree", "_style_slider", "_style_scrollbar",
        "selected_focus", "grabber_highlight", "grabber_pressed",
        "font_selected_color",
    ):
        assert token in THEME


def test_dynamic_ui_roots_are_themed_once_to_avoid_restyling_every_child():
    assert "The branded root already styles its complete subtree." in MAIN
    assert "ancestor is CanvasLayer or ancestor is Window or ancestor == self" in MAIN
    assert 'UI_THEME.apply(node, "", true)' in MAIN


def test_runtime_branding_only_targets_overlay_container_roots():
    assert "var is_visual_root := node is PanelContainer" in MAIN
    assert "is_visual_root and (ancestor is CanvasLayer or ancestor is Window or ancestor == self)" in MAIN


def test_label_hierarchy_is_consistent_without_overwriting_semantic_status_colours():
    assert "label.has_theme_color_override(\"font_color\")" in THEME
    assert "var is_heading := label.text.to_upper().contains(\"WISE CITY\")" in THEME
    assert "accent if is_heading else TEXT" in THEME
