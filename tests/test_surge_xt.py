"""Surge XT's controls are patch properties: declared in order, reconciled from patch_set, never in Reset."""

import json

from common.parameter import Symbol
from modalapi.pedalboard import _patch_parameters
from modalapi.plugin import Plugin
from plugins.customization import lookup
from plugins.surge_xt import PATCH_SYMBOL, SURGE_URI, _folder_at, _read_patches, patch_list, patch_tree

_BASE = SURGE_URI + ":"
_CUTOFF = Symbol("a_filter1_cutoff")


def _bundle(tmp_path, rows) -> str:
    (tmp_path / "surge-patches.json").write_text(json.dumps(rows))
    _read_patches.cache_clear()
    return str(tmp_path)


def _plugin(tmp_path, rows):
    customization = lookup(SURGE_URI)
    info = {"bundles": [_bundle(tmp_path, rows)]}
    params = _patch_parameters(customization, info, "surge")
    return Plugin("surge", params, info, uri=SURGE_URI, customization=customization)


def test_patch_row_is_first_then_playing_order(tmp_path):
    plugin = _plugin(tmp_path, [["Pads", "A"], ["Pads", "B"]])
    symbols = list(plugin.parameters)
    assert symbols[0] == PATCH_SYMBOL
    assert symbols[1:4] == ["a_env1_attack", "a_env1_decay", "a_env1_sustain"]
    assert len(symbols) == 1 + 48


def test_patch_values_reconcile_from_patch_set(tmp_path):
    plugin = _plugin(tmp_path, [["Pads", "A"]])
    assert plugin.apply_patch_value(_BASE + "a_filter1_cutoff", "0.75")
    assert plugin.parameters[_CUTOFF].value == 0.75


def test_patch_set_for_unowned_property_or_junk_is_ignored(tmp_path):
    plugin = _plugin(tmp_path, [["Pads", "A"]])
    assert not plugin.apply_patch_value(_BASE + "something_else", "0.5")
    assert not plugin.apply_patch_value(_BASE + "a_filter1_cutoff", "not-a-number")
    assert plugin.parameters[_CUTOFF].value == 0.5


def test_patch_parameters_travel_as_patch_properties(tmp_path):
    plugin = _plugin(tmp_path, [["Pads", "A"]])
    assert all(p.patch_uri is not None for s, p in plugin.parameters.items())


def test_patch_row_is_an_enumeration_of_patch_names(tmp_path):
    rows = [["Pads", "A"], ["Pads", "B"], ["3rd party / Someone", "C"]]
    param = _plugin(tmp_path, rows).parameters[PATCH_SYMBOL]
    assert [label for label, _ in param.get_enum_value_list()] == ["A", "B", "C"]
    assert [value for _, value in param.get_enum_value_list()] == [0.0, 0.5, 1.0]


def test_missing_patch_list_leaves_a_plain_row(tmp_path, monkeypatch):
    monkeypatch.setattr("plugins.surge_xt._BUNDLE_DIRS", ())
    _read_patches.cache_clear()
    customization = lookup(SURGE_URI)
    params = _patch_parameters(customization, {"bundles": [str(tmp_path)]}, "surge")
    assert not params[PATCH_SYMBOL].enum_values


def test_tree_splits_categories_and_third_party_folders(tmp_path):
    root = patch_tree(patch_list([_bundle(tmp_path, [["Pads", "A"], ["3rd party / Someone/Sub", "B"], ["3rd party / Someone", "C"]])]))
    assert list(root.folders) == ["Pads", "3rd party"]
    someone = root.folders["3rd party"].folders["Someone"]
    assert [n for n, _ in someone.patches] == ["C"]
    assert [n for n, _ in someone.folders["Sub"].patches] == ["B"]


def test_folder_lookup_follows_the_path(tmp_path):
    root = patch_tree(patch_list([_bundle(tmp_path, [["Pads", "A"], ["3rd party / Someone/Sub", "B"]])]))
    assert [n for n, _ in _folder_at(root, ("Pads",)).patches] == ["A"]
    assert [n for n, _ in _folder_at(root, ("3rd party", "Someone", "Sub")).patches] == ["B"]
    assert not _folder_at(root, ("Nope",)).patches


def test_patch_list_falls_back_to_known_bundle_dirs(tmp_path, monkeypatch):
    _read_patches.cache_clear()
    bundle = _bundle(tmp_path, [["Pads", "A"]])
    monkeypatch.setattr("plugins.surge_xt._BUNDLE_DIRS", (str(bundle),))
    assert patch_list([]) == (("Pads", "A"),)
