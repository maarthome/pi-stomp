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

"""Shortcircuit XT's parameter window: a Select part row ahead of the macros.

The plugin owns the folder (shared with its MOD panel) and the load mode; this window
asks it for listings and paths to load, and filters the files by the kind chosen."""

from __future__ import annotations

import posixpath
import time

from common.parameter import Parameter, ScalePoint, Symbol
from modalapi.plugin import Plugin
from modalapi.plugin_customization import PatchParam, extra_data_as
from pistomp.controller import ControlType
from pistomp.input.event import ControllerEvent, SwitchEvent, SwitchEventKind
from plugins.base import _BACK_TWEAK_ID
from plugins.customization import PluginCustomization, register
from plugins.parameter_window import ParameterWindow
from uilib.dialog import MessageDialog
from uilib.menu import Menu, MenuItem
from plugins.shortcircuit_xt.data import (
    BROWSE_URI,
    LOAD_MODE_URI,
    LOAD_PATH_URI,
    SCXT_URI,
    Listing,
    ScxtData,
    is_wave,
    patch_scxt,
)

SELECT_SYMBOL = Symbol("select_part")
KINDS = ("Part", "Wave")
LOAD_MODES = ("Add", "Replace")
_LOADING_SECONDS = 2.5
_UP = ".. (up)"
_MACRO_COUNT = 16


def _macro_index(param: Parameter) -> int | None:
    sym = str(param.symbol)
    if len(sym) < 2 or sym[0] != "p" or not sym[1:].isdigit():
        return None
    i = int(sym[1:])
    return i if i < _MACRO_COUNT else None


def _scxt_param_label(plugin: Plugin, param: Parameter) -> str | None:
    data = extra_data_as(plugin, ScxtData)
    i = _macro_index(param)
    if data is None or i is None or i >= len(data.names):
        return None
    return data.names[i] or None


def _kind_points(_bundles: list[str]) -> list[ScalePoint]:
    return [ScalePoint(label=k, value=float(i)) for i, k in enumerate(KINDS)]


def folder_items(listing: Listing, wave: bool) -> list[tuple[str, str, bool]]:
    """(label, path, is_folder) rows of a listing, files filtered by kind."""
    rows: list[tuple[str, str, bool]] = [(_UP, posixpath.dirname(listing.folder.rstrip("/")) or "/", True)]
    rows += [("/" + name, posixpath.join(listing.folder, name), True) for name in listing.folders]
    rows += [(name, posixpath.join(listing.folder, name), False) for name in listing.files if is_wave(name) == wave]
    return rows


class _BackMenu(Menu):
    """A selection menu that the back tweak closes, as it closes the parameter window."""

    def on_event(self, event: ControllerEvent) -> bool:
        if (
            isinstance(event, SwitchEvent)
            and event.kind is SwitchEventKind.PRESS
            and event.controller.type == ControlType.KNOB
            and event.controller.id == _BACK_TWEAK_ID
        ):
            self._dismiss()
            return True
        return super().on_event(event)


class ScxtWindow(ParameterWindow):
    """Select part opens Part / Wave, then the folder menus; the rest are the macros."""

    plugin: Plugin
    _awaiting: int | None = None
    _loading: tuple[MessageDialog, float] | None = None

    def edit_symbol(self, symbol: Symbol, rotations: int, multiplier: float = 1.0) -> bool:
        if symbol == SELECT_SYMBOL:
            return False
        return super().edit_symbol(symbol, rotations, multiplier)

    def open_selection_dialog(self, parameter: Parameter) -> bool:
        if parameter.symbol != SELECT_SYMBOL:
            return super().open_selection_dialog(parameter)
        lcd = self.handler.lcd
        if lcd is None:
            return True
        current = self._kind(parameter)
        items: list[MenuItem] = [(label, self._choose_kind, (parameter, i), i == current) for i, label in enumerate(KINDS)]
        self._menu(items, "Select part", default_item=KINDS[current])
        return True

    def _menu(self, items: list[MenuItem], title: str, default_item: str | None = None) -> None:
        lcd = self.handler.lcd
        if lcd is None:
            return
        menu = _BackMenu(
            title=title,
            items=items,
            auto_destroy=True,
            default_item=default_item,
            max_width=180,
            max_height=200,
            auto_dismiss=True,
            action=lambda _event, item: item[1](item[2]),
        )
        lcd.pstack.push_panel(menu)

    @staticmethod
    def _kind(parameter: Parameter) -> int:
        return 1 if parameter.value >= 0.5 else 0

    def _choose_kind(self, args: tuple[Parameter, int]) -> None:
        parameter, kind = args
        parameter.reconcile(float(kind))
        self._browse("")

    def _browse(self, folder: str) -> None:
        data = extra_data_as(self.plugin, ScxtData)
        self._awaiting = data.listings if data is not None else 0
        self.handler.ws_bridge.send_patch_string(self.plugin.instance_id, BROWSE_URI, folder)

    def tick(self) -> None:
        super().tick()
        self._close_loading()
        if self._awaiting is None:
            return
        data = extra_data_as(self.plugin, ScxtData)
        if data is None or data.listing is None or data.listings <= self._awaiting:
            return
        self._awaiting = None
        self._open_folder(data.listing)

    def _open_folder(self, listing: Listing) -> None:
        lcd = self.handler.lcd
        param = self.plugin.parameters.get(SELECT_SYMBOL)
        if lcd is None or param is None:
            return
        wave = self._kind(param) == 1
        items: list[MenuItem] = [
            (label, self._browse if is_folder else self._load, path)
            for label, path, is_folder in folder_items(listing, wave)
        ]
        title = posixpath.basename(listing.folder.rstrip("/")) or listing.folder
        self._menu(items, f"{KINDS[1 if wave else 0]}: {title}")

    def _load(self, path: str) -> None:
        items: list[MenuItem] = [(label, self._load_with, (path, i)) for i, label in enumerate(LOAD_MODES)]
        self._menu(items, posixpath.basename(path))

    def _load_with(self, args: tuple[str, int]) -> None:
        path, mode = args
        bridge = self.handler.ws_bridge
        bridge.send_patch_param(self.plugin.instance_id, LOAD_MODE_URI, float(mode))
        bridge.send_patch_string(self.plugin.instance_id, LOAD_PATH_URI, path)
        self._show_loading(posixpath.basename(path))

    def _show_loading(self, name: str) -> None:
        lcd = self.handler.lcd
        if lcd is None:
            return
        dialog = MessageDialog(lcd.pstack, f"Loading {name}...", title="Please wait", dismissable=False)
        lcd.pstack.push_panel(dialog)
        self._loading = (dialog, time.monotonic() + _LOADING_SECONDS)

    def _close_loading(self) -> None:
        lcd = self.handler.lcd
        if self._loading is None or lcd is None:
            return
        dialog, deadline = self._loading
        if time.monotonic() < deadline:
            return
        self._loading = None
        if dialog in lcd.pstack.stack:
            lcd.pstack.pop_panel(dialog)


register(
    SCXT_URI,
    customization=PluginCustomization(
        window_cls=ScxtWindow,
        patch_params=(PatchParam(symbol=SELECT_SYMBOL, uri=SCXT_URI + "-select_part", label="Select part", enum_fn=_kind_points),),
        param_label_fn=_scxt_param_label,
    ),
    patch_data_fn=patch_scxt,
)
