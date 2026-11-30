# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of pi-stomp.
#
# pi-stomp is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# pi-stomp is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with pi-stomp.  If not, see <https://www.gnu.org/licenses/>.

"""Surge XT (maarthome/surge LV2): its controls are LV2 patch properties, not control
ports, so the parameter window lists them as patch parameters. The first row picks the
patch (category menu, then patches); the rest follow in playing order."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache

from common.parameter import Parameter, ScalePoint, Symbol
from modalapi.plugin_customization import PatchParam, PluginCustomization
from plugins.customization import register
from plugins.parameter_window import ParameterWindow

SURGE_URI = "https://surge-synthesizer.github.io/lv2/surge-xt"
_BASE = SURGE_URI + ":"
_PATCH_FILE = "surge-patches.json"
_MY_PRESETS = "My presets"
_THIRD_PARTY = "3rd party"

PATCH_SYMBOL = Symbol("patch")

# storage id, label, default (normalised); the order is the display order
_KNOBS: tuple[tuple[str, str, float], ...] = (
    ("a_env1_attack", "Amp Attack", 0.0),
    ("a_env1_decay", "Amp Decay", 0.5),
    ("a_env1_sustain", "Amp Sustain", 1.0),
    ("a_env1_release", "Amp Release", 0.3),
    ("a_vca_level", "Amp Gain", 0.5),
    ("a_env2_attack", "Filter Attack", 0.0),
    ("a_env2_decay", "Filter Decay", 0.5),
    ("a_env2_sustain", "Filter Sustain", 0.0),
    ("a_env2_release", "Filter Release", 0.3),
    ("a_filter1_cutoff", "Cutoff", 0.5),
    ("a_filter1_resonance", "Resonance", 0.0),
    ("a_filter1_envmod", "Filter Env Amt", 0.5),
    ("a_level_o1", "Osc 1 Level", 0.8),
    ("a_level_o2", "Osc 2 Level", 0.0),
    ("a_level_o3", "Osc 3 Level", 0.0),
    ("a_volume", "Scene Level", 0.8),
    ("volume", "Master Volume", 0.8),
    ("a_pitch", "Pitch", 0.5),
    ("a_portamento", "Portamento", 0.0),
    ("a_pbrange_dn", "Bend Down", 0.08),
    ("a_pbrange_up", "Bend Up", 0.08),
    ("a_drift", "Osc Drift", 0.0),
    ("a_noisecol", "Noise Color", 0.5),
    ("a_filter2_cutoff", "Filter 2 Cutoff", 0.5),
    ("a_filter2_resonance", "Filter 2 Resonance", 0.0),
    ("a_filter2_envmod", "Filter 2 Env Amt", 0.5),
    ("a_filter1_keytrack", "Filter 1 Keytrack", 0.5),
    ("a_filter2_keytrack", "Filter 2 Keytrack", 0.5),
    ("a_f_balance", "Filter Balance", 0.5),
    ("a_lowcut", "Highpass", 0.0),
    ("a_ws_drive", "Waveshaper Drive", 0.5),
    ("a_level_ring12", "Ring 1x2 Level", 0.0),
    ("a_level_ring23", "Ring 2x3 Level", 0.0),
    ("a_level_noise", "Noise Level", 0.0),
    ("a_level_pfg", "Mixer Gain", 0.5),
    ("a_vca_velsense", "Amp Velocity", 1.0),
    ("a_pan", "Pan", 0.5),
    ("a_pan2", "Width", 0.5),
    ("a_send_fx_1", "FX 1 Send", 0.0),
    ("a_send_fx_2", "FX 2 Send", 0.0),
    *((f"macro_{i}", f"Macro {i + 1}", 0.0) for i in range(8)),
)


@lru_cache(maxsize=4)
def _read_patches(path: str) -> tuple[tuple[str, str], ...]:
    try:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return ()
    return tuple((str(r[0]), str(r[1])) for r in rows)


def patch_list(bundles: list[str]) -> tuple[tuple[str, str], ...]:
    """(category, name) of every patch, in the plugin's own order."""
    for bundle in bundles:
        patches = _read_patches(os.path.join(bundle, _PATCH_FILE))
        if patches:
            return patches
    return ()


def patch_value(index: int, count: int) -> float:
    return index / (count - 1) if count > 1 else 0.0


def _patch_scale_points(bundles: list[str]) -> list[ScalePoint]:
    patches = patch_list(bundles)
    if len(patches) < 2:
        return []
    return [ScalePoint(label=name, value=patch_value(i, len(patches))) for i, (_, name) in enumerate(patches)]


@dataclass
class _Folder:
    folders: dict[str, _Folder] = field(default_factory=dict)
    patches: list[tuple[str, float]] = field(default_factory=list)


def patch_tree(patches: tuple[tuple[str, str], ...]) -> _Folder:
    root = _Folder()
    for i, (category, name) in enumerate(patches):
        node = root
        for part in (p.strip() for p in category.split("/")):
            if part:
                node = node.folders.setdefault(part, _Folder())
        node.patches.append((name, patch_value(i, len(patches))))
    return root


class SurgeWindow(ParameterWindow):
    """Parameter window whose top row opens the patch menus instead of an editor."""

    def edit_symbol(self, symbol: Symbol, rotations: int, multiplier: float = 1.0) -> bool:
        if symbol == PATCH_SYMBOL:
            return False
        return super().edit_symbol(symbol, rotations, multiplier)

    def open_selection_dialog(self, parameter: Parameter) -> bool:
        if parameter.symbol != PATCH_SYMBOL or not parameter.enum_values:
            return super().open_selection_dialog(parameter)
        self._open_folder(patch_tree(patch_list(self._bundles())), "Patch", parameter, with_presets=True)
        return True

    def _bundles(self) -> list[str]:
        return [str(b) for b in (self.plugin.info or {}).get("bundles") or []]

    def _open_folder(self, node: _Folder, title: str, parameter: Parameter, *, with_presets: bool = False) -> None:
        lcd = self.handler.lcd
        if lcd is None:
            return
        items: list[tuple] = []
        if with_presets:
            items.append((_MY_PRESETS, self._open_presets, None))
        for name, child in node.folders.items():
            items.append((name, self._open_child, (child, name, parameter)))
        for name, value in node.patches:
            items.append((name, self._pick_patch, (parameter, value), abs(parameter.value - value) < 1e-6))
        lcd.draw_selection_menu(items, title, auto_dismiss=True)

    def _open_child(self, args: tuple[_Folder, str, Parameter]) -> None:
        child, name, parameter = args
        self._open_folder(child, name, parameter)

    def _pick_patch(self, args: tuple[Parameter, float]) -> None:
        parameter, value = args
        self.handler.parameter_ui_value_commit(parameter, value)

    def _open_presets(self, _arg: None) -> None:
        lcd = self.handler.lcd
        if lcd is None:
            return
        presets = self.handler.plugin_user_presets(self.plugin)
        items: list[tuple] = [(label, self._load_preset, uri) for label, uri in presets]
        if not items:
            items.append(("(none saved)", None, None))
        lcd.draw_selection_menu(items, _MY_PRESETS, auto_dismiss=True)

    def _load_preset(self, uri: str) -> None:
        self.handler.load_plugin_preset(self.plugin, uri)


_PATCH_PARAMS = (
    PatchParam(symbol=PATCH_SYMBOL, uri=_BASE + "surgext-mod-patch", label="Patch", enum_fn=_patch_scale_points),
    *(PatchParam(symbol=Symbol(sid), uri=_BASE + sid, label=label, default=default) for sid, label, default in _KNOBS),
)

register(SURGE_URI, customization=PluginCustomization(window_cls=SurgeWindow, patch_params=_PATCH_PARAMS))
