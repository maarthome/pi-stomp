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

"""Make MOD-UI's pedalboard view zoom to fit the plugins on it.

Stock MOD-UI never zooms to the plugins you placed: on a big screen they sit in a
small corner. This adds a ``fitContent`` method to the pedalboard widget that zooms
and centres on the bounding box of all plugins (never beyond MOD-UI's own maximum
zoom), and calls it

  * about a third of a second after a pedalboard has loaded, and
  * when the F key is pressed (not while typing, not with Ctrl/Alt/Meta).

MOD-UI is its own package; an upgrade reverts this, so deploy.sh reapplies it. The
browser caches the script by version, so reload the page with Ctrl+F5.

Exit codes: 0 already patched, 10 patched now, 2 refused.
"""

import argparse
import glob
import os
import shutil
import sys
import tempfile

DEFAULT_TARGET = "/opt/pistomp/venvs/mod-ui/share/mod/html/js/pedalboard.js"
SEARCH = ("/opt/pistomp/mod-ui/html/js/pedalboard.js",
          "/opt/pistomp/venvs/mod-ui/share/mod/html/js/pedalboard.js",
          "/opt/pistomp/venvs/mod-ui/lib/python*/site-packages/**/html/js/pedalboard.js",
          "/usr/share/mod/html/js/pedalboard.js")
BACKUP_SUFFIX = ".pistomp-orig"
MARKER = "pistomp: fit the pedalboard"

ANCHOR_METHOD = "    zoomIn: function () {"
ANCHOR_KEY = "        // TELEPORT_KEY splits whatever the pointer is on. Never while typing, and never\n"
ANCHOR_LOAD = """                if (! self.pedalboard('fitToWindow')) {
                    self.pedalboard('adapt', true)
                }
                ourCallback()
"""

METHOD = """    // pistomp: fit the pedalboard. Zooms and centres on the bounding box of all plugins.
    fitContent: function (duration) {
        var self = $(this)
        var plugins = self.data('plugins')
        var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
        for (var instance in plugins) {
            var el = plugins[instance]
            if (!el || !el.length) {
                continue
            }
            var w = el[0].offsetWidth, h = el[0].offsetHeight
            if (!w || !h) {
                continue
            }
            x0 = Math.min(x0, el[0].offsetLeft)
            y0 = Math.min(y0, el[0].offsetTop)
            x1 = Math.max(x1, el[0].offsetLeft + w)
            y1 = Math.max(y1, el[0].offsetTop + h)
        }
        if (x0 === Infinity) {
            return false
        }
        var pad = 40
        var parent = self.parent()
        var scale = Math.min(parent.width() / (x1 - x0 + 2 * pad), parent.height() / (y1 - y0 + 2 * pad))
        scale = Math.min(self.data('maxScale'), Math.max(self.data('minScale'), scale))
        self.pedalboard('zoom', scale, (x0 + x1) / 2, (y0 + y1) / 2, parent.width() / 2, parent.height() / 2, duration)
        return true
    },

"""

KEY = """        // pistomp: fit the pedalboard. F zooms to all plugins; never while typing.
        $(document).keydown(function (e) {
            if (e.ctrlKey || e.metaKey || e.altKey || e.which !== 70) {
                return
            }
            var tag = (e.target.tagName || '').toLowerCase()
            if (tag == 'input' || tag == 'textarea' || tag == 'select' || e.target.isContentEditable) {
                return
            }
            self.pedalboard('fitContent', 400)
        })

"""

LOAD = """                if (! self.pedalboard('fitToWindow')) {
                    self.pedalboard('adapt', true)
                }
                setTimeout(function () { self.pedalboard('fitContent', 0) }, 300)
                ourCallback()
"""


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _write(path, text):
    mode = os.stat(path).st_mode
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".patch-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, mode & 0o7777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def find_targets():
    found = []
    for pattern in SEARCH:
        for hit in sorted(glob.glob(pattern, recursive=True)):
            if hit not in found:
                found.append(hit)
    return found or [DEFAULT_TARGET]


def patch(target, check_only):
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
    for anchor in (ANCHOR_METHOD, ANCHOR_KEY, ANCHOR_LOAD):
        if source.count(anchor) != 1:
            print(f"refusing to patch {target}: expected exactly one\n  {anchor.strip().splitlines()[0]}", file=sys.stderr)
            print("MOD-UI's pedalboard.js has changed; the patch needs rewriting.", file=sys.stderr)
            return 2
    backup = target + BACKUP_SUFFIX
    if not os.path.exists(backup):
        shutil.copy2(target, backup)
    patched = (source.replace(ANCHOR_METHOD, METHOD + ANCHOR_METHOD)
                     .replace(ANCHOR_KEY, KEY + ANCHOR_KEY)
                     .replace(ANCHOR_LOAD, LOAD))
    _write(target, patched)
    print(f"patched: {target}  (backup at {backup})")
    return 10


def restore(target):
    backup = target + BACKUP_SUFFIX
    if not os.path.exists(backup):
        print(f"no backup at {backup}", file=sys.stderr)
        return 2
    shutil.copy2(backup, target)
    print(f"restored: {target}")
    return 10


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", default=None)
    parser.add_argument("--check", action="store_true", help="report, change nothing")
    parser.add_argument("--restore", action="store_true", help="put the stock file back")
    args = parser.parse_args()
    targets = [args.target] if args.target else find_targets()
    codes = [restore(t) if args.restore else patch(t, args.check) for t in targets]
    return 2 if 2 in codes else 10 if 10 in codes else 0


if __name__ == "__main__":
    sys.exit(main())
