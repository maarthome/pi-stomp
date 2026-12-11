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


"""atom:Path properties exposed as file-picking parameters."""

from __future__ import annotations

import urllib.parse

import modalapi.pedalboard as pedalboard
from common.parameter import Parameter, PortInfo, ScalePoint, Symbol, TTL_ENUMERATION
from modalapi.user_files import UserFile

_PATH = "http://lv2plug.in/ns/ext/atom#Path"
_BASE = "urn:brummer:ratatouille#"

_INFO = {
    "parameters": [
        {"uri": _BASE + "Neural_Model", "label": "Neural Model A", "type": _PATH,
         "fileTypes": ["nammodel", "nam", "json"]},
        {"uri": _BASE + "irfile", "label": "IR File", "type": _PATH, "fileTypes": ["ir", "wav"]},
        {"uri": _BASE + "eqpos", "label": "EQ position", "type": "http://lv2plug.in/ns/ext/atom#Int"},
    ]
}

_FILES = {
    "nammodel,nam,json": [UserFile("Amp B.nam", "/u/NAM Models/Amp B.nam"),
                          UserFile("Amp A.nam", "/u/NAM Models/Amp A.nam")],
    "ir,wav": [UserFile("Cab.wav", "/u/IRs/Cab.wav")],
}


def _stub_files(monkeypatch):
    monkeypatch.setattr(pedalboard, "list_user_files",
                        lambda root, types: _FILES.get(",".join(types), []))


def test_path_properties_become_enumerations(monkeypatch):
    _stub_files(monkeypatch)
    params = pedalboard._file_parameters(_INFO, "ratatouille0", "http://localhost:80/")

    assert set(params) == {Symbol("Neural_Model"), Symbol("irfile")}

    model = params[Symbol("Neural_Model")]
    assert [sp["label"] for sp in model.enum_values] == ["Amp A.nam", "Amp B.nam"]
    assert model.path_choices == ("/u/NAM Models/Amp A.nam", "/u/NAM Models/Amp B.nam")
    assert model.patch_uri == _BASE + "Neural_Model"
    assert model.maximum == 1.0


def test_property_without_files_is_omitted(monkeypatch):
    monkeypatch.setattr(pedalboard, "list_user_files", lambda root, types: [])
    assert pedalboard._file_parameters(_INFO, "ratatouille0", "http://localhost:80/") == {}


def _param(paths: tuple[str, ...]) -> Parameter:
    info = PortInfo(
        symbol="Neural_Model",
        name="Neural Model A",
        ranges={"minimum": 0.0, "maximum": float(len(paths) - 1), "default": 0.0},
        properties=[TTL_ENUMERATION],
        scalePoints=[ScalePoint(label=p.rsplit("/", 1)[-1], value=float(i)) for i, p in enumerate(paths)],
    )
    return Parameter(info, 0.0, None, "ratatouille0", patch_uri=_BASE + "Neural_Model", path_choices=paths)


def test_echoed_path_reconciles_to_its_index():
    paths = ("/u/NAM Models/Amp A.nam", "/u/NAM Models/Amp B.nam")
    param = _param(paths)
    assert urllib.parse.unquote(urllib.parse.quote(paths[1])) in param.path_choices
    assert param.path_choices.index(paths[1]) == 1


def test_folder_rows_walk_the_tree():
    from plugins.file_browser import UP, common_root, folder_of, folder_rows

    paths = (
        "/u/user-files/Aida DSP Models/Converted/Mesa.json",
        "/u/user-files/Aida DSP Models/Fender.aidax",
        "/u/user-files/NAM Models/Boost Pack/Fortin.nam",
        "/u/user-files/NAM Models/Clean.nam",
    )
    root = common_root(paths)
    assert root == "/u/user-files"

    assert folder_rows(paths, root, root) == [
        ("/Aida DSP Models", "/u/user-files/Aida DSP Models", True),
        ("/NAM Models", "/u/user-files/NAM Models", True),
    ]

    nam = folder_rows(paths, "/u/user-files/NAM Models", root)
    assert nam[0] == (UP, root, True)
    assert [label for label, _, is_folder in nam if not is_folder] == ["Clean.nam"]
    assert ("/Boost Pack", "/u/user-files/NAM Models/Boost Pack", True) in nam

    assert folder_of(paths[2], root) == "/u/user-files/NAM Models/Boost Pack"
