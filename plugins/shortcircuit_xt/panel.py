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

"""Shortcircuit XT: browse and load parts, instruments and samples from the pi-Stomp.

The plugin owns the folder, the cursor and the load mode, shared with its MOD panel.
This panel sends it commands and paints the view it reports back."""

from __future__ import annotations

from typing_extensions import override

from common.parameter import Parameter
from modalapi.plugin import Plugin
from modalapi.plugin_customization import extra_data_as
from plugins.customization import PluginCustomization, register
from plugins.fullscreen import FullscreenPluginPanel
from plugins.parameter_window import ParameterWindow
from plugins.shortcircuit_xt.data import (
    HW_CMD_URI,
    LOAD_MODES,
    SCXT_URI,
    BrowserEntry,
    BrowserView,
    ScxtData,
    patch_scxt,
)
from uilib.box import Box
from uilib.config import Config
from uilib.misc import TextHAlign, get_text_size
from uilib.text import Button, TextWidget

_W = 320
_H = 240
_BTN_H = 28
_BTN_GAP = 2
_MARGIN = 4
_HEADER_H = 22
_ROWS = 8
_ROW_H = 22
_CURSOR_BG = (40, 70, 110)
_FOLDER_FG = (255, 200, 80)
_FILE_FG = (230, 230, 230)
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


def _row_text(entry: BrowserEntry) -> str:
    if entry.is_up:
        return ".. (up)"
    return "/" + entry.name if entry.is_folder else entry.name


class ScxtPanel(FullscreenPluginPanel[None]):
    """NAV turns the cursor and clicks Open (enter a folder, load a file); Tweak 2 press goes back."""

    plugin: Plugin

    def snapshot_state(self) -> None:
        return None

    def apply_state(self, state: None) -> None:  # noqa: ARG002
        pass

    def build_widgets(self) -> None:
        font = Config().get_font("small")
        _, line_h = get_text_size("", font)
        v_margin = max(0, (_ROW_H - line_h) // 2)

        self._header = TextWidget(
            box=Box.xywh(_MARGIN, 2, _W - 2 * _MARGIN, _HEADER_H),
            text="",
            font=font,
            parent=self,
            text_halign=TextHAlign.LEFT,
            h_margin=0,
            v_margin=v_margin,
        )
        self._rows = [
            TextWidget(
                box=Box.xywh(_MARGIN, 2 + _HEADER_H + i * _ROW_H, _W - 2 * _MARGIN, _ROW_H),
                text="",
                font=font,
                parent=self,
                text_halign=TextHAlign.LEFT,
                h_margin=3,
                v_margin=v_margin,
            )
            for i in range(_ROWS)
        ]
        self._view: BrowserView | None = None
        self._shown: BrowserView | None = None

        assert self._btn_bypass is not None
        self._btn_bypass.visible = False
        self._btn_open = Button(
            box=self._btn_bypass.box,
            text="Open",
            font=self._btn_font,
            v_margin=self._btn_v_margin,
            outline_radius=4,
            parent=self,
            action=lambda *_: self._send("e"),
        )
        self.add_sel_widget(self._btn_open)
        self._btn_reset.set_text("Macros")
        self._btn_reset.action = lambda *_: self._open_macros()

        self._send("r")
        self._paint()

    def _send(self, command: str) -> None:
        self.handler.ws_bridge.send_patch_string(self.plugin.instance_id, HW_CMD_URI, command)

    def _open_macros(self) -> None:
        self._on_dismiss()
        lcd = self.handler.lcd
        assert lcd is not None
        lcd.pstack.push_panel(
            ParameterWindow(
                plugin=self.plugin,
                handler=self.handler,
                on_dismiss=self.handler.hide_fullscreen_panel,
                badge_fn=self._badge_fn,
            )
        )

    @override
    def input_step(self, direction: int, count: int, multiplier: float = 1.0) -> bool:
        view = self._view
        for _ in range(count):
            self._send("d" if direction > 0 else "u")
        if view is not None:
            moved = max(0, min(view.count - 1, view.cursor + direction * count))
            self._view = BrowserView(
                load_mode=view.load_mode,
                groups=view.groups,
                folder=view.folder,
                cursor=moved,
                count=view.count,
                top=view.top,
                entries=view.entries,
            )
            self._paint()
        return True

    @override
    def tick(self) -> None:
        super().tick()
        data = extra_data_as(self.plugin, ScxtData)
        if data is not None and data.view is not None and data.view is not self._shown:
            self._shown = data.view
            self._view = data.view
            self._paint()

    def _paint(self) -> None:
        view = self._view
        if view is None:
            self._header.set_text("Reading folder...")
            for row in self._rows:
                row.set_text("")
            return
        mode = LOAD_MODES[view.load_mode] if 0 <= view.load_mode < len(LOAD_MODES) else ""
        self._header.set_text(f"{view.folder}  [{mode}]  {view.groups} groups")
        for i, row in enumerate(self._rows):
            if i >= len(view.entries):
                row.set_text("")
                row.set_background((0, 0, 0))
                continue
            entry = view.entries[i]
            row.set_text(_row_text(entry))
            row.set_foreground(_FOLDER_FG if entry.is_folder else _FILE_FG)
            row.set_background(_CURSOR_BG if view.top + i == view.cursor else (0, 0, 0))


register(
    SCXT_URI,
    customization=PluginCustomization(panel_cls=ScxtPanel, param_label_fn=_scxt_param_label),
    patch_data_fn=patch_scxt,
)
