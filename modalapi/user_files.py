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


"""User-file listings for LV2 path properties, sourced from mod-ui.

mod-ui indexes every configured user-files location and knows each file's LV2
file type, so asking it keeps pi-stomp out of the business of mapping types to
folders and extensions.
"""

from __future__ import annotations

import logging
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass

import pistomp.httpclient as req

_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class UserFile:
    basename: str
    fullname: str


def list_user_files(root_uri: str, file_types: Sequence[str]) -> list[UserFile]:
    """The user files matching *file_types*, sorted by name. Empty when mod-ui
    is unreachable or the plugin declares no types."""
    if not file_types:
        return []
    url = root_uri + "files/list?types=" + urllib.parse.quote(",".join(file_types))
    try:
        resp = req.get(url, headers={"Cache-Control": "no-cache"}, timeout=_TIMEOUT_S)
        payload = resp.json()
    except Exception:
        logging.warning("Could not list user files for %s", ",".join(file_types))
        return []
    entries = payload.get("files") if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        return []
    files: list[UserFile] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        basename, fullname = e.get("basename"), e.get("fullname")
        if isinstance(basename, str) and isinstance(fullname, str):
            files.append(UserFile(basename=basename, fullname=fullname))
    files.sort(key=lambda f: f.basename.lower())
    return files
