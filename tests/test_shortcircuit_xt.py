"""Shortcircuit XT: macro names and folder listings arrive as patch properties."""

from dataclasses import replace

from common.parameter import Parameter
from modalapi.plugin import Plugin
from plugins.customization import lookup, patch_extra_data
from plugins.shortcircuit_xt import SCXT_URI
from modalapi.pedalboard import _patch_parameters
from plugins.shortcircuit_xt.data import LISTING_URI, Listing, ScxtData, parse_chunk
from plugins.shortcircuit_xt.window import KINDS, SELECT_SYMBOL, folder_items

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



def _chunk(index: int, total: int, entries: str) -> ScxtData:
    data = patch_extra_data(SCXT_URI, LISTING_URI, f'"{index}/{total}|/samples|{entries}"')
    assert isinstance(data, ScxtData)
    return data


def test_listing_assembled_from_chunks():
    first = _chunk(1, 2, "DPads|FMDin TEST.scp").merged_with(None)
    assert isinstance(first, ScxtData) and first.listing is None
    done = _chunk(2, 2, "FKick.wav").merged_with(first)
    assert isinstance(done, ScxtData)
    assert done.listing == Listing(folder="/samples", folders=("Pads",), files=("MDin TEST.scp", "Kick.wav"))
    assert done.listings == 1
    again = _chunk(1, 1, "DPads").merged_with(done)
    assert isinstance(again, ScxtData) and again.listings == 2


def test_chunk_out_of_order_starts_over():
    first = _chunk(1, 3, "DPads").merged_with(None)
    skipped = _chunk(3, 3, "FKick.wav").merged_with(first)
    assert isinstance(skipped, ScxtData)
    assert skipped.listing is None and skipped.pending == ()


def test_names_survive_a_listing():
    names = patch_extra_data(SCXT_URI, _NAMES_URI, "Cutoff~Drive")
    assert names is not None
    merged = _chunk(1, 1, "DPads").merged_with(names.merged_with(None))
    assert isinstance(merged, ScxtData)
    assert merged.names == ("Cutoff", "Drive") and merged.listing is not None


def test_malformed_chunk_ignored():
    assert parse_chunk("x/2|/a|DPads") is None
    assert parse_chunk("3/2|/a|DPads") is None
    assert patch_extra_data(SCXT_URI, LISTING_URI, "garbage") is None


def test_folder_rows_filter_by_kind():
    listing = Listing(folder="/samples/brass", folders=("Z8",), files=("Horn.sfz", "Horn.wav", "Mix.scp"))
    parts = folder_items(listing, wave=False)
    assert parts[0] == ("ShortCircuit-XT", "", True)
    assert parts[1] == (".. (up)", "/samples", True)
    assert parts[2] == ("/Z8", "/samples/brass/Z8", True)
    assert [r[0] for r in parts[3:]] == ["Horn.sfz", "Mix.scp"]
    assert [r[0] for r in folder_items(listing, wave=True)[3:]] == ["Horn.wav"]


def test_select_part_offers_part_and_wave():
    params = _patch_parameters(lookup(SCXT_URI), {}, "scxt")
    assert list(params) == [SELECT_SYMBOL]
    assert [v["label"] for v in params[SELECT_SYMBOL].enum_values] == list(KINDS)
    assert params[SELECT_SYMBOL].value == 0.0
