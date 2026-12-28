#!/usr/bin/env bash
# Install the Ctrl+S beta separately from the v3.4 checkout on main.
set -euo pipefail

installer=$(mktemp)
trap 'rm -f -- "$installer"' EXIT
curl -fsSL --retry 2 --connect-timeout 15 --max-time 90 \
    'https://raw.githubusercontent.com/matinmt3/proxycl/5aa142571f8f4aa5c8893aea62d5f75a058d288c/install.sh' \
    -o "$installer"
digest=$(sha256sum "$installer")
if [[ ${digest%% *} != f320aef41bf1b04d366b69e751961dc6d3f892f33d24196c555adbdf7134c670 ]]; then
    echo 'REVMAMAD installer checksum mismatch. Please try again.' >&2
    exit 1
fi

# Keep stdin attached to the keyboard for the interactive menu.
export REVMAMAD_BRANCH=codex/telegram-v5-beta2
export REVMAMAD_DIR="${REVMAMAD_DIR:-$HOME/Revmamad-v5-beta2}"
bash "$installer"
