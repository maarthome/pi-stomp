#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Install this checkout on the pi-Stomp. Deploy only - nothing is built here;
# build-pi-stomp.sh runs the checks.
#
# This is a wrapper around upstream's deploy.sh, which does the real work and keeps
# getting fixes: the rsync with its exclude list, the `git describe` version stamp that
# modhandler reads ahead of dpkg, and the two MOD-UI patches that a mod-ui package
# upgrade reverts. Wrapping it rather than reimplementing it means those stay current.
#
# Usage:
#   ./deploy-pi-stomp.sh              deploy to the pi-Stomp
#   ./deploy-pi-stomp.sh --dry-run    show what rsync would change, copy nothing
#   ./deploy-pi-stomp.sh -?           this help
#
# Devices (no flag = all of them):
#   --pistomp     pi-Stomp          pistomp@pistomp.local
#
# The pi-Stomp is the only device this repo targets: it is the pi-Stomp's own software.
# There is nothing to install on the Zynthian, the PiPedal or this dev Pi, so those
# flags do not exist here. The other repos have them.
#
# Where things go:
#   pi-Stomp      source          /home/pistomp/pi-stomp               (REMOTE_DIR in deploy.sh)
#                 version stamp   /home/pistomp/pi-stomp/.deployed-version
#                                 `git describe --tags --always --dirty`, plus the
#                                 package version it sits on top of
#                 MOD-UI patches  symlink patch and fit-to-plugins patch, reapplied
#                                 every deploy and mod-ui restarted if they changed
#   not copied    tests, debian, build.sh, setup, *.md, *.yml, *.json, *.toml, *.lock,
#                 .venv, __pycache__, .git - see the exclude list in deploy.sh
#
# Options:
#   --dry-run       ask deploy.sh's rsync what it would change, and change nothing
#   -?, -h, --help  this help
#
# Environment:
#   PISTOMP=pistomp@pistomp.local    ssh target, this is the default. Split into
#                                   PISTOMP_USER and PISTOMP_HOST for deploy.sh.
#   SSH_TIMEOUT=8                   seconds to wait for the device before skipping it
#
# If the pi-Stomp cannot be reached it is skipped, reported, and the exit code is 1.
#
# The version stamp needs upstream's tags in this checkout:
#   git fetch upstream --tags

set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

PISTOMP="${PISTOMP:-pistomp@pistomp.local}"
SSH_TIMEOUT="${SSH_TIMEOUT:-8}"
DRY_RUN=0
SKIPPED=()

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | grep -v SPDX-License-Identifier | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        --pistomp)      ;;                      # the only device; accepted for symmetry
        --dry-run)      DRY_RUN=1 ;;
        '-?'|-h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1 (see -?)" >&2; exit 1 ;;
    esac
    shift
done

log()  { printf '\n==> %s\n' "$*"; }
skip() { SKIPPED+=("$1: $2"); echo "    SKIPPED - $2"; }

PISTOMP_USER="${PISTOMP%@*}"
PISTOMP_HOST="${PISTOMP#*@}"
export PISTOMP_USER PISTOMP_HOST

reachable() {
    ssh -o BatchMode=yes -o ConnectTimeout="$SSH_TIMEOUT" -o StrictHostKeyChecking=accept-new \
        "$PISTOMP" true 2>/dev/null
}

log "pi-Stomp ($PISTOMP)"
if ! reachable; then
    skip pistomp "cannot reach $PISTOMP (powered off, or no ssh key?)"
    log "Summary"
    printf '    skipped:\n      %s\n' "${SKIPPED[@]}"
    exit 1
fi

if ! git describe --tags --always --dirty='*' >/dev/null 2>&1; then
    echo "    WARNING: no git version here, so the device falls back to the package version."
    echo "             git fetch upstream --tags"
fi

if [ "$DRY_RUN" = "1" ]; then
    log "Dry run: what the deploy would change on $PISTOMP"
    # deploy.sh has no dry-run of its own, so ask rsync directly with the same
    # exclude list. The version stamp and the MOD-UI patches are not run.
    rsync -az --delete --dry-run --itemize-changes \
        --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' \
        --exclude='.pytest_cache' --exclude='.ruff_cache' --exclude='.coverage' \
        --exclude='.DS_Store' --exclude='.claude' --exclude='.github' \
        --exclude='typings' \
        --exclude='.deployed-version' \
        --exclude='.git' --exclude='.gitignore' --exclude='tests' \
        --exclude='debian' --exclude='build.sh' \
        --exclude='setup' --exclude='*.md' --exclude='*.yml' --exclude='*.yaml' \
        --exclude='*.json' --exclude='*.toml' --exclude='*.lock' \
        --filter='protect .git-meta' \
        ./ "$PISTOMP:/home/pistomp/pi-stomp/"
    echo
    echo "    Nothing changed. The version stamp and the MOD-UI patches are skipped in a dry run."
    exit 0
fi

log "Running upstream's deploy.sh"
./deploy.sh

log "Summary"
echo "    deployed: pistomp"
echo "    nothing skipped"
