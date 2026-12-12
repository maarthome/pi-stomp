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


"""Folder-by-folder navigation over a file parameter's paths.

A path property's choices arrive as a flat list of absolute paths; players want
to walk the folders they filed them under, so the rows are derived per folder:
a parent entry, the subfolders, then that folder's own files.
"""

from __future__ import annotations

import os
import posixpath
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from common.parameter import Parameter

UP = ".. (up)"

# Everything the pedal can load lives under here; mod-ui indexes the same tree,
# but only the folders its own type conventions recognise.
USER_FILES_ROOT = os.environ.get("MOD_USER_FILES_DIR") or os.path.expanduser("~/data/user-files")


def common_root(paths: Sequence[str]) -> str:
    """The deepest folder containing every path; "/" when they share nothing."""
    if not paths:
        return "/"
    root = posixpath.dirname(paths[0])
    for p in paths[1:]:
        while root != "/" and not p.startswith(root.rstrip("/") + "/"):
            root = posixpath.dirname(root)
    return root or "/"


def folder_rows(paths: Sequence[str], folder: str, root: str) -> list[tuple[str, str, bool]]:
    """``(label, path, is_folder)`` for *folder*: the parent, then subfolders,
    then files. Folders are prefixed "/" so they read apart from the files."""
    base = folder.rstrip("/")
    prefix = base + "/"
    rows: list[tuple[str, str, bool]] = []
    if base != root.rstrip("/"):
        rows.append((UP, posixpath.dirname(base) or "/", True))

    folders: set[str] = set()
    files: list[tuple[str, str, bool]] = []
    for p in paths:
        if not p.startswith(prefix):
            continue
        rest = p[len(prefix) :]
        head, sep, _ = rest.partition("/")
        if sep:
            folders.add(head)
        else:
            files.append((rest, p, False))

    rows += [("/" + name, posixpath.join(base, name), True) for name in sorted(folders, key=str.lower)]
    rows += sorted(files, key=lambda r: r[0].lower())
    return rows


def folder_of(path: str, root: str) -> str:
    """The folder to open for a selected *path*, falling back to *root*."""
    folder = posixpath.dirname(path)
    return folder if folder.startswith(root.rstrip("/")) else root


def suffixes_of(paths: Sequence[str]) -> frozenset[str]:
    """The extensions a parameter already accepts, taken from its own choices."""
    return frozenset(posixpath.splitext(p)[1].lower() for p in paths if posixpath.splitext(p)[1])


def browse_root(paths: Sequence[str]) -> str:
    """The user-files tree when the choices live under it, else their own root."""
    root = USER_FILES_ROOT.rstrip("/")
    if root and all(p.startswith(root + "/") for p in paths):
        return root
    return common_root(paths)


def scan_folder(folder: str, suffixes: frozenset[str], root: str) -> list[tuple[str, str, bool]]:
    """``(label, path, is_folder)`` read off the filesystem: the parent, every
    subfolder, then the files this parameter accepts. Subfolders appear even
    when they hold nothing loadable, so a tree can be walked to its leaves."""
    rows: list[tuple[str, str, bool]] = []
    base = folder.rstrip("/")
    if base != root.rstrip("/"):
        rows.append((UP, posixpath.dirname(base) or root, True))
    try:
        entries = sorted(os.scandir(base), key=lambda e: e.name.lower())
    except OSError:
        return rows
    for e in entries:
        if e.name.startswith("."):
            continue
        if e.is_dir():
            rows.append(("/" + e.name, e.path, True))
    for e in entries:
        if e.name.startswith(".") or not e.is_file():
            continue
        if posixpath.splitext(e.name)[1].lower() in suffixes:
            rows.append((e.name, e.path, False))
    return rows


def add_choice(parameter: "Parameter", path: str) -> int:
    """The index of *path* among the parameter's choices, appending it first if
    the scan turned up a file mod-ui had not indexed."""
    if path in parameter.path_choices:
        return parameter.path_choices.index(path)
    index = len(parameter.path_choices)
    parameter.path_choices = parameter.path_choices + (path,)
    parameter.enum_values.append({"label": posixpath.basename(path), "value": float(index)})
    parameter.declared_maximum = float(index)
    parameter.maximum = float(index)
    return index
