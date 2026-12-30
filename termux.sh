#!/usr/bin/env bash
# Install the v5 beta separately from the v3.4 checkout on main.
set -euo pipefail

installer=$(mktemp)
trap 'rm -f -- "$installer"' EXIT
curl -fsSL --retry 2 --connect-timeout 15 --max-time 90 \
    'https://raw.githubusercontent.com/matinmt3/proxycl/f4db766e37a17f2528eb21bae479f8934081f0ed/install.sh' \
    -o "$installer"
digest=$(sha256sum "$installer")
if [[ ${digest%% *} != fd9d691dc1e162fd2cacd204fa778b124298a53335992d46bcd9e1255c3461e7 ]]; then
    echo 'REVMAMAD installer checksum mismatch. Please try again.' >&2
    exit 1
fi

# Keep stdin attached to the keyboard for the interactive menu.
export REVMAMAD_BRANCH=codex/telegram-v5-beta4
export REVMAMAD_DIR="${REVMAMAD_DIR:-$HOME/Revmamad-v5-beta4}"
bash "$installer"
