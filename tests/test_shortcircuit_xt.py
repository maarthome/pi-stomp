"""Shortcircuit XT: macro names and the file browser view arrive as patch properties."""

from dataclasses import replace

from common.parameter import Parameter
from modalapi.plugin import Plugin
from plugins.customization import lookup, patch_extra_data
from plugins.shortcircuit_xt import SCXT_URI
from plugins.shortcircuit_xt.data import HW_VIEW_URI, BrowserEntry, ScxtData, parse_view

_NAMES_URI = SCXT_URI + "-macro_names"


def _plugin() -> tuple[Plugin, Parameter, Parameter, Parameter]:
    p0 = Parameter({"symbol": "p0", "name": "Macro 1"}, 0.0, None, "scxt")
    p3 = Parameter({"symbol": "p3", "name": "Macro 4"}, 0.0, None, "scxt")
    other = Parameter({"symbol": "gain", "name": "Gain"}, 0.0, None, "scxt")
    plugin = Plugin("scxt", {p0.symbol: p0, p3.symbol: p3, other.symbol: other}, {}, uri=SCXT_URI, customization=lookup(SCXT_URI))
    return plugin, p0, p3, other


def test_port_names_until_names_arrive():
    plugin, p0, _, _ = _plugin()
    assert plugin.param_label(p0) == "Macro 1"


def test_macro_names_from_patch_set():
    plugin, p0, p3, other = _plugin()
    extra = patch_extra_data(SCXT_URI, _NAMES_URI, '"Cutoff~Macro 2~Drive~"')
    assert extra is not None
    plugin.customization = replace(plugin.customization, extra_data=extra)
    assert plugin.param_label(p0) == "Cutoff"
    assert plugin.param_label(p3) == "Macro 4"  # empty name keeps the port name
    assert plugin.param_label(other) == "Gain"


def test_other_properties_ignored():
    assert patch_extra_data(SCXT_URI, SCXT_URI + "-names", "x") is None


_VIEW = "1|2|/home/pistomp/.local/share|1|5|0|U..|DZ8 factory|FMDin TEST.scp|FPad.sfz|FKick.wav"


def test_browser_view_parsed():
    view = parse_view('"' + _VIEW + '"')
    assert view is not None
    assert (view.load_mode, view.groups, view.cursor, view.count, view.top) == (1, 2, 1, 5, 0)
    assert view.folder == "/home/pistomp/.local/share"
    assert view.entries[0] == BrowserEntry("..", True, True)
    assert view.entries[1] == BrowserEntry("Z8 factory", True, False)
    assert view.entries[2] == BrowserEntry("MDin TEST.scp", False, False)


def test_malformed_view_ignored():
    assert parse_view("1|2") is None
    assert parse_view("x|2|/a|0|1|0|U..") is None
    assert patch_extra_data(SCXT_URI, HW_VIEW_URI, "garbage") is None


def test_names_and_view_keep_each_other():
    names = patch_extra_data(SCXT_URI, _NAMES_URI, "Cutoff~Drive")
    view = patch_extra_data(SCXT_URI, HW_VIEW_URI, _VIEW)
    assert isinstance(names, ScxtData) and isinstance(view, ScxtData)
    merged = view.merged_with(names)
    assert isinstance(merged, ScxtData)
    assert merged.names == ("Cutoff", "Drive")
    assert merged.view == view.view
    again = names.merged_with(merged)
    assert isinstance(again, ScxtData)
    assert again.view == view.view and again.names == ("Cutoff", "Drive")
