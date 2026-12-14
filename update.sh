#!/usr/bin/env bash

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

# update.sh — bring the pedal up to date, packages first, then this fork.
#
# The pi-stomp .deb installs into /opt/pistomp/pi-stomp, the same tree deploy.sh
# rsyncs into, so a package upgrade replaces this fork with upstream's packaged
# source. The package is also the only thing that carries venv dependencies, the
# systemd unit, mod-host and MOD-UI -- deploy.sh ships python and nothing else.
# Hence the order: upgrade, merge, verify, deploy.
#
#     ./update.sh                 # everything
#     ./update.sh --no-packages   # skip the device apt upgrade
#     ./update.sh --no-merge      # don't touch upstream
#     ./update.sh --no-tests      # skip the test/pyright gate
#
# Override PISTOMP_HOST / PISTOMP_USER if your device differs from the default.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

HOST="${PISTOMP_HOST:-pistomp.local}"
USER="${PISTOMP_USER:-pistomp}"
TARGET="${USER}@${HOST}"

# Upstream ships these three broken in 3.4.0: the wifi/Bluetooth menu tests fail
# on a clean upstream checkout too (missing disconnect calls, an extra ScanCmd,
# stale snapshots). Drop them from this list once upstream repairs them.
BROKEN_UPSTREAM_TESTS=(
    --ignore=tests/v3/test_wifi_menu.py
    --ignore=tests/v3/test_bluetooth_menu.py
    --ignore=tests/v3/test_wifi_menu_navigation.py
)

do_packages=1
do_merge=1
do_tests=1
for arg in "$@"; do
    case "$arg" in
        --no-packages) do_packages=0 ;;
        --no-merge)    do_merge=0 ;;
        --no-tests)    do_tests=0 ;;
        -h|--help)     sed -n '20,31p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "ERROR: uncommitted changes -- commit or stash before updating." >&2
    git status --short --untracked-files=no >&2
    exit 1
fi

echo "==> Updating this checkout"
before=$(git rev-parse HEAD)
git pull --ff-only
# Bash reads a script lazily, by byte offset, so pulling a new update.sh out from
# under a running one executes garbage. Restart when the pull rewrote this file.
if [ "${PISTOMP_UPDATE_REEXEC:-0}" != 1 ] && ! git diff --quiet "${before}" HEAD -- "${BASH_SOURCE[0]##*/}"; then
    echo "==> update.sh itself changed; restarting with the new version"
    PISTOMP_UPDATE_REEXEC=1 exec "${BASH_SOURCE[0]}" "$@"
fi

if [ "$do_packages" = 1 ]; then
    echo "==> Upgrading packages on ${TARGET} (replaces the deployed fork; deploy follows)"
    ssh "${TARGET}" "sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq \
        && sudo DEBIAN_FRONTEND=noninteractive apt-get -y upgrade"
    ssh "${TARGET}" 'dpkg-query --show --showformat="pi-stomp package: \${Version}\n" pi-stomp'
fi

if [ "$do_merge" = 1 ]; then
    if ! git remote get-url upstream >/dev/null 2>&1; then
        git remote add upstream https://github.com/TreeFallSound/pi-stomp.git
    fi
    echo "==> Merging upstream"
    git fetch upstream --tags
    if ! git merge upstream/main; then
        echo "ERROR: merge conflicts -- resolve, commit, then re-run with --no-merge." >&2
        exit 1
    fi
    git push origin HEAD
fi

echo "==> Syncing dependencies"
uv sync

if [ "$do_tests" = 1 ]; then
    echo "==> Tests"
    # -v names each test as it finishes and carries the percentage; -q gives the
    # percentage but not the name, which is no help when a run wedges.
    uv run pytest -v "${BROKEN_UPSTREAM_TESTS[@]}"
    echo "==> pyright"
    uv run pyright
fi

./deploy.sh

echo "==> Deployed $(git describe --tags --always --dirty='*')"
