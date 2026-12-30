"""The Presets row on a Toob plugin's parameter window.

A Toob plugin that ships LV2 presets gets a "Presets" row at the top of its
list; pressing it lists the presets and picking one loads it
through mod-ui. This file is deliberately separate from upstream's tests: the
row has twice been dropped while resolving a parameter_window.py conflict in
upstream's favour, and a file upstream does not have cannot be lost that way.
"""

from __future__ import annotations

from unittest.mock import patch

from common.parameter import BYPASS_SYMBOL, PortInfo, Symbol
from modalapi.parameter import Parameter
from modalapi.plugin import Plugin
from modalapi.ws_protocol import PluginPresetMessage
from plugins.parameter_window import ParameterWindow
from tests.types import SystemFixture
from uilib.misc import InputEvent

TOOB_ML_URI = "http://two-play.com/plugins/toob-ml"
OTHER_VENDOR_URI = "http://moddevices.com/plugins/caps/Noisegate"
PRESETS = [("Clean", f"{TOOB_ML_URI}#clean"), ("Crunch", f"{TOOB_ML_URI}#crunch")]


def _plugin(uri: str) -> Plugin:
    params = {
        BYPASS_SYMBOL: Parameter(PortInfo(symbol=BYPASS_SYMBOL, name="bypass"), 0.0, None, "ml"),
        Symbol("gain"): Parameter(
            PortInfo(symbol=Symbol("gain"), name="Gain", ranges={"minimum": 0.0, "maximum": 1.0, "default": 0.5}),
            0.5,
            None,
            "ml",
        ),
    }
    plugin = Plugin("ml", params, {}, "Simulator", uri=uri)
    plugin.pedalboard_snapshot = {sym: float(p.value or 0.0) for sym, p in params.items()}
    return plugin


def _open(v3_system: SystemFixture, uri: str) -> Plugin:
    handler = v3_system.handler
    assert handler.current
    plugin = _plugin(uri)
    handler.current.pedalboard.plugins = [plugin]
    handler.current.pedalboard.connections = []
    handler.lcd.link_data(handler.pedalboard_list, handler.current, v3_system.hw.footswitches)
    handler.lcd.draw_main_panel()
    lcd = handler.lcd
    lcd.main_panel.sel_widget(lcd.w_plugins[0])
    lcd.main_panel.input_event(InputEvent.LONG_CLICK)
    handler.poll_lcd_updates()
    return plugin


def _window(v3_system: SystemFixture) -> ParameterWindow:
    panel = v3_system.handler.lcd.pstack.current
    assert isinstance(panel, ParameterWindow)
    return panel


def test_plugin_with_presets_gets_the_row(v3_system: SystemFixture):
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        _open(v3_system, TOOB_ML_URI)
        window = _window(v3_system)
        assert window._preset_row is not None
        assert window.chosen_preset_label() == ""


def test_picking_a_preset_loads_it(v3_system: SystemFixture):
    handler = v3_system.handler
    with (
        patch.object(type(handler), "plugin_presets", return_value=PRESETS),
        patch.object(type(handler), "load_plugin_preset", return_value=True) as mock_load,
    ):
        plugin = _open(v3_system, TOOB_ML_URI)
        window = _window(v3_system)
        window._load_preset(PRESETS[1])
        mock_load.assert_called_once_with(plugin, PRESETS[1][1])
        assert window.chosen_preset_label() == "Crunch"


def test_plugin_without_presets_has_no_row(v3_system: SystemFixture):
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=[]):
        _open(v3_system, TOOB_ML_URI)
        assert _window(v3_system)._preset_row is None


def test_any_vendor_gets_the_row(v3_system: SystemFixture):
    """Not Toob-only: a plugin from anyone gets the row when it has presets."""
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        _open(v3_system, OTHER_VENDOR_URI)
        assert _window(v3_system)._preset_row is not None


def test_a_plugin_from_another_vendor_without_presets_has_no_row(v3_system: SystemFixture):
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=[]):
        _open(v3_system, OTHER_VENDOR_URI)
        assert _window(v3_system)._preset_row is None


def test_the_row_shows_the_preset_mod_ui_reports(v3_system: SystemFixture):
    """No pick on the device: mod-ui announces the preset on connect, so the row
    is right after a reboot too."""
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        plugin = _open(v3_system, TOOB_ML_URI)
        plugin.preset_uri = PRESETS[0][1]
        assert _window(v3_system).chosen_preset_label() == "Clean"


def test_a_snapshot_change_moves_the_row(v3_system: SystemFixture):
    """A pedalboard snapshot carries a preset per plugin; mod-ui announces the
    change with `preset`, and the row follows it."""
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        plugin = _open(v3_system, TOOB_ML_URI)
        plugin.preset_uri = PRESETS[0][1]
        window = _window(v3_system)
        assert window.chosen_preset_label() == "Clean"
        handler._handle_ws_message(PluginPresetMessage(instance="ml", preset_uri=PRESETS[1][1]))
        assert plugin.preset_uri == PRESETS[1][1]
        assert window.chosen_preset_label() == "Crunch"


def test_mod_ui_clearing_the_preset_empties_the_row(v3_system: SystemFixture):
    """mod-ui sends `null` once the plugin's state no longer matches the preset."""
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        plugin = _open(v3_system, TOOB_ML_URI)
        plugin.preset_uri = PRESETS[0][1]
        window = _window(v3_system)
        handler._handle_ws_message(PluginPresetMessage(instance="ml", preset_uri=""))
        assert plugin.preset_uri == ""
        assert window.chosen_preset_label() == ""


def test_a_preset_saved_after_the_list_was_read_is_named_from_its_uri(v3_system: SystemFixture):
    handler = v3_system.handler
    with patch.object(type(handler), "plugin_presets", return_value=PRESETS):
        plugin = _open(v3_system, TOOB_ML_URI)
        plugin.preset_uri = "file:///home/pistomp/.lv2/My%20Lead.lv2#MyLead"
        assert _window(v3_system).chosen_preset_label() == "MyLead"
