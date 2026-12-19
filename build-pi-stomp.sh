#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Prepare and check this checkout. pi-stomp is Python, so there is nothing to compile:
# "building" here means syncing the venv and running the checks that must pass before
# a deploy. Copies nothing to a device; deploy-pi-stomp.sh does that.
#
# Usage:
#   ./build-pi-stomp.sh              uv sync, then pyright and pytest
#   ./build-pi-stomp.sh --no-tests   sync and pyright only
#   ./build-pi-stomp.sh --deb        build the Debian package (see the note below)
#   ./build-pi-stomp.sh -?           this help
#
# Options:
#   --no-tests      skip pytest (pyright still runs; it must stay clean)
#   --no-pyright    skip pyright as well, sync only
#   --snapshots     run pytest with --snapshot-update, then show what changed
#   --deb           run upstream's build.sh. It only works inside a pi-gen-pistomp
#                   tree, where this repo sits at debpkgs/pi-stomp: it sources
#                   ../../scripts/build-common.sh. From a standalone checkout it
#                   cannot run, and the script says so instead of failing obscurely.
#   -?, -h, --help  this help
#
# Devices: the pi-Stomp is the only one this repo targets, and it runs the source
# directly, so no per-CPU build exists here. --pi4 and --pi5 are therefore not
# options; the other repos have them.
#
# The image's own package version is not what a deploy reports: deploy-pi-stomp.sh
# stamps `git describe` into .deployed-version on the device, and modhandler reads
# that ahead of dpkg. Upstream's tags must be in this checkout for that to work.

set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
ROOT="$PWD"

DO_TESTS=1
DO_PYRIGHT=1
DO_SNAPSHOTS=0
DO_DEB=0

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | grep -v SPDX-License-Identifier | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        --no-tests)     DO_TESTS=0 ;;
        --no-pyright)   DO_PYRIGHT=0; DO_TESTS=0 ;;
        --snapshots)    DO_SNAPSHOTS=1 ;;
        --deb)          DO_DEB=1 ;;
        '-?'|-h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1 (see -?)" >&2; exit 1 ;;
    esac
    shift
done

log() { printf '\n==> %s\n' "$*"; }

command -v uv >/dev/null || { echo "uv not found; this repo's dependencies live in a uv venv" >&2; exit 1; }

log "uv sync"
uv sync

if [ "$DO_PYRIGHT" = "1" ]; then
    log "pyright"
    uv run pyright
fi

if [ "$DO_SNAPSHOTS" = "1" ]; then
    log "pytest --snapshot-update"
    uv run pytest --snapshot-update
    log "snapshots that changed"
    git status --short -- tests || true
elif [ "$DO_TESTS" = "1" ]; then
    log "pytest"
    uv run pytest
fi

if [ "$DO_DEB" = "1" ]; then
    if [ -f "$ROOT/../../scripts/build-common.sh" ]; then
        log "Debian package (upstream build.sh)"
        "$ROOT/build.sh"
    else
        log "Debian package: not possible from here"
        echo "    build.sh needs ../../scripts/build-common.sh, so it only runs with this"
        echo "    repo checked out as debpkgs/pi-stomp inside pi-gen-pistomp."
        echo "    Build the image there; this checkout deploys source, not a package."
        exit 1
    fi
fi

log "Done"
echo "    Nothing was copied to the pi-Stomp. Run ./deploy-pi-stomp.sh for that."
