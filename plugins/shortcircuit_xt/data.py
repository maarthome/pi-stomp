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

"""What Shortcircuit XT reports as patch properties: macro names and the file browser view."""

from __future__ import annotations

from dataclasses import dataclass

from modalapi.plugin_customization import PluginExtraData

SCXT_URI = "https://github.com/maarthome/shortcircuit-xt#lv2"
MACRO_NAMES_URI = SCXT_URI + "-macro_names"
HW_VIEW_URI = SCXT_URI + "-hw_view"
HW_CMD_URI = SCXT_URI + "-hw_cmd"

LOAD_MODES = ("Add to part", "Replace part", "Replace group")


@dataclass(frozen=True)
class BrowserEntry:
    name: str
    is_folder: bool
    is_up: bool


@dataclass(frozen=True)
class BrowserView:
    load_mode: int
    groups: int
    folder: str
    cursor: int
    count: int
    top: int
    entries: tuple[BrowserEntry, ...]


@dataclass(frozen=True)
class ScxtData(PluginExtraData):
    names: tuple[str, ...] = ()
    view: BrowserView | None = None

    def merged_with(self, prior: PluginExtraData | None) -> PluginExtraData:
        if not isinstance(prior, ScxtData):
            return self
        return ScxtData(names=self.names or prior.names, view=self.view or prior.view)


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return text


def _entry(raw: str) -> BrowserEntry:
    if raw.startswith("U"):
        return BrowserEntry(name="..", is_folder=True, is_up=True)
    return BrowserEntry(name=raw[1:], is_folder=raw.startswith("D"), is_up=False)


def parse_view(value: str) -> BrowserView | None:
    parts = _unquote(value).split("|")
    if len(parts) < 6:
        return None
    try:
        return BrowserView(
            load_mode=int(parts[0]),
            groups=int(parts[1]),
            folder=parts[2],
            cursor=int(parts[3]),
            count=int(parts[4]),
            top=int(parts[5]),
            entries=tuple(_entry(p) for p in parts[6:] if p),
        )
    except ValueError:
        return None


def patch_scxt(param_uri: str, value: str) -> ScxtData | None:
    if param_uri == MACRO_NAMES_URI:
        return ScxtData(names=tuple(n.strip() for n in _unquote(value).split("~")))
    if param_uri == HW_VIEW_URI:
        view = parse_view(value)
        return ScxtData(view=view) if view is not None else None
    return None
