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

"""Teach MOD-UI's file index to follow symlinked directories.

``FilesList`` walks ``~/data/user-files/<TypeFolder>`` with ``os.walk``, which
lists a linked directory but never descends into it. Models kept inside a
plugin bundle and linked into user-files are therefore invisible to the web
GUI, while the pi-Stomp display -- which scans the disk itself -- shows them.
This replaces that one walk with a loop-safe equivalent that does follow links.

MOD-UI is its own package; an upgrade reverts this, so deploy.sh reapplies it.

Exit codes: 0 already patched, 10 patched now (restart MOD-UI), 2 refused.
"""

import argparse
import os
import shutil
import sys
import tempfile
import warnings

DEFAULT_TARGET = "/opt/pistomp/venvs/mod-ui/lib/python3.11/site-packages/mod/webserver.py"
BACKUP_SUFFIX = ".pistomp-orig"
MARKER = "_pistomp_walk"

# MOD-UI has written this walk two ways: the older one inlines the join, the one
# in 3.4.2 assigns basepath first. Each variant is anchored with the line above it
# so it cannot match the other os.walk calls in the file (zip import, HTML digest).
ANCHOR_VARIANTS = (
    (
        "            for root, dirs, files in os.walk(os.path.join(USER_FILES_DIR, datadir)):",
        "            for root, dirs, files in _pistomp_walk(os.path.join(USER_FILES_DIR, datadir)):",
    ),
    (
        "            basepath = os.path.join(USER_FILES_DIR, datadir)\n"
        "            for root, dirs, files in os.walk(basepath):",
        "            basepath = os.path.join(USER_FILES_DIR, datadir)\n"
        "            for root, dirs, files in _pistomp_walk(basepath):",
    ),
)
ANCHOR_CLASS = "class FilesList(JsonRequestHandler):"

HELPER = '''def _pistomp_walk(top):
    """os.walk that follows directory symlinks, skipping loops.

    Yields the same (root, dirs, files) triples. A directory is visited once
    per real path, so a link pointing back up its own tree terminates instead
    of recursing forever.
    """
    seen = set()
    stack = [top]
    while stack:
        path = stack.pop()
        try:
            real = os.path.realpath(path)
        except OSError:
            continue
        if real in seen:
            continue
        seen.add(real)
        try:
            entries = list(os.scandir(path))
        except OSError:
            continue
        dirs = []
        files = []
        for entry in entries:
            try:
                is_dir = entry.is_dir()
            except OSError:
                continue
            (dirs if is_dir else files).append(entry.name)
        yield path, dirs, files
        stack.extend(os.path.join(path, name) for name in dirs)


'''


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _write(path: str, text: str) -> None:
    """Replace *path* atomically, keeping its mode."""
    mode = os.stat(path).st_mode
    directory = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".patch-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, mode & 0o7777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def patch(target: str, check_only: bool) -> int:
    if not os.path.isfile(target):
        print(f"not found, nothing to do: {target}")
        return 0

    source = _read(target)

    if MARKER in source:
        print(f"already patched: {target}")
        return 0
    if check_only:
        print(f"not patched: {target}")
        return 10

    found = [(a, b) for a, b in ANCHOR_VARIANTS if source.count(a) == 1]
    if len(found) != 1:
        print(f"refusing to patch {target}: no single known FilesList walk", file=sys.stderr)
        for a, _ in ANCHOR_VARIANTS:
            print(f"  tried: {a.splitlines()[-1].strip()} ({source.count(a)} matches)", file=sys.stderr)
        print("MOD-UI's FilesList has changed; the patch needs rewriting.", file=sys.stderr)
        return 2
    anchor_call, patched_call = found[0]
    if source.count(ANCHOR_CLASS) != 1:
        print(f"refusing to patch {target}: no unique '{ANCHOR_CLASS}'", file=sys.stderr)
        return 2

    backup = target + BACKUP_SUFFIX
    if not os.path.exists(backup):
        shutil.copy2(target, backup)

    patched = source.replace(anchor_call, patched_call).replace(ANCHOR_CLASS, HELPER + ANCHOR_CLASS)
    with warnings.catch_warnings():
        # MOD-UI's own source raises SyntaxWarning (an unescaped regex); not ours to fix,
        # and it would print on every deploy.
        warnings.simplefilter("ignore")
        compile(patched, target, "exec")  # never leave MOD-UI unimportable
    _write(target, patched)
    print(f"patched: {target}  (backup at {backup})")
    return 10


def restore(target: str) -> int:
    backup = target + BACKUP_SUFFIX
    if not os.path.exists(backup):
        print(f"no backup at {backup}", file=sys.stderr)
        return 2
    shutil.copy2(backup, target)
    print(f"restored: {target}")
    return 10


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", default=DEFAULT_TARGET)
    parser.add_argument("--check", action="store_true", help="report, change nothing")
    parser.add_argument("--restore", action="store_true", help="put the stock file back")
    args = parser.parse_args()

    if args.restore:
        return restore(args.target)
    return patch(args.target, args.check)


if __name__ == "__main__":
    sys.exit(main())
