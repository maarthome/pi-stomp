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

"""A selection menu that the back tweak closes, as it closes the parameter window."""

from __future__ import annotations

from pistomp.controller import ControlType
from pistomp.input.event import ControllerEvent, SwitchEvent, SwitchEventKind
from plugins.base import _BACK_TWEAK_ID
from uilib.menu import Menu, MenuItem


class BackMenu(Menu):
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


def push_menu(lcd, items: list[MenuItem], title: str, default_item: str | None = None) -> None:
    lcd.pstack.push_panel(
        BackMenu(
            title=title,
            items=items,
            auto_destroy=True,
            default_item=default_item,
            max_width=180,
            max_height=200,
            auto_dismiss=True,
            action=lambda _event, item: item[1](item[2]),
        )
    )
