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

"""What Shortcircuit XT reports as patch properties: its macro names and folder listings."""

from __future__ import annotations

from dataclasses import dataclass, replace

from modalapi.plugin_customization import PluginExtraData

SCXT_URI = "https://github.com/maarthome/shortcircuit-xt#lv2"
MACRO_NAMES_URI = SCXT_URI + "-macro_names"
BROWSE_URI = SCXT_URI + "-browse"
LISTING_URI = SCXT_URI + "-listing"
LOAD_MODE_URI = SCXT_URI + "-load_mode"
LOAD_PATH_URI = SCXT_URI + "-load_path"

_WAVE_EXTENSIONS = (".wav", ".flac", ".mp3", ".opus", ".aif", ".aiff")


def is_wave(name: str) -> bool:
    return name.lower().endswith(_WAVE_EXTENSIONS)


@dataclass(frozen=True)
class ListingChunk:
    index: int
    total: int
    folder: str
    entries: tuple[str, ...]


@dataclass(frozen=True)
class Listing:
    folder: str
    folders: tuple[str, ...]
    files: tuple[str, ...]


@dataclass(frozen=True)
class ScxtData(PluginExtraData):
    names: tuple[str, ...] = ()
    chunk: ListingChunk | None = None
    pending: tuple[ListingChunk, ...] = ()
    listing: Listing | None = None
    # completed listings; the same folder listed twice still counts as a new answer
    listings: int = 0

    def merged_with(self, prior: PluginExtraData | None) -> PluginExtraData:
        base = prior if isinstance(prior, ScxtData) else ScxtData()
        chunk = self.chunk
        if chunk is None:
            return replace(base, names=self.names)
        have = base.pending
        if chunk.index == 1:
            have = ()
        elif not have or (have[-1].index, have[-1].total, have[-1].folder) != (chunk.index - 1, chunk.total, chunk.folder):
            return replace(base, pending=())
        have = (*have, chunk)
        if len(have) < chunk.total:
            return replace(base, pending=have)
        entries = [e for c in have for e in c.entries]
        listing = Listing(
            folder=chunk.folder,
            folders=tuple(e[1:] for e in entries if e.startswith("D")),
            files=tuple(e[1:] for e in entries if e.startswith("F")),
        )
        return replace(base, pending=(), listing=listing, listings=base.listings + 1)


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return text


def parse_chunk(value: str) -> ListingChunk | None:
    """One piece of a folder listing: "<n>/<total>|<folder>|<D or F><name>|..."."""
    parts = _unquote(value).split("|")
    if len(parts) < 2:
        return None
    index, _, total = parts[0].partition("/")
    try:
        chunk = ListingChunk(index=int(index), total=int(total), folder=parts[1], entries=tuple(p for p in parts[2:] if p))
    except ValueError:
        return None
    return chunk if 1 <= chunk.index <= chunk.total else None


def patch_scxt(param_uri: str, value: str) -> ScxtData | None:
    if param_uri == MACRO_NAMES_URI:
        return ScxtData(names=tuple(n.strip() for n in _unquote(value).split("~")))
    if param_uri == LISTING_URI:
        chunk = parse_chunk(value)
        return ScxtData(chunk=chunk) if chunk is not None else None
    return None
