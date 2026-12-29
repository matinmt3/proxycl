#!/usr/bin/env bash
# REVMAMAD development preview - staged updates preserve the previous runtime.
# Use bash <(curl -fsSL <raw-install-url>) to keep keyboard input available.

set -euo pipefail

REPO_URL="${REVMAMAD_REPO-https://github.com/matinmt3/proxycl.git}"
REPO_BRANCH="${REVMAMAD_BRANCH-codex/telegram-v5-beta4}"
REPO_DIR="${REVMAMAD_DIR-${HOME:-}/Revmamad-v5-beta4}"
CLONE_DIR=""
EXISTING_CHECKOUT=false

info() { printf '\n[+] %s\n' "$*"; }
fail() { printf '\n[x] %s\n' "$*" >&2; exit 1; }

cleanup() {
    # Only remove the temporary directory created by this installer.
    if [[ -n "$CLONE_DIR" && -d "$CLONE_DIR" ]]; then
        rm -rf -- "$CLONE_DIR"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

git_network() {
    # A public install must not consume the menu's keyboard input asking for Git credentials.
    GIT_TERMINAL_PROMPT=0 git -c http.lowSpeedLimit=1 -c http.lowSpeedTime=30 "$@"
}

check_runtime() {
    python -c 'import main, httpx, yaml, tqdm; from Crypto.Cipher import AES; AES.new(bytes(16), AES.MODE_ECB).encrypt(bytes(16))'
}

command -v pkg >/dev/null 2>&1 || fail "Run this installer inside Termux on Android. For Windows/Linux, follow README.md."
[[ -n "$REPO_URL" && -n "$REPO_BRANCH" && -n "$REPO_DIR" ]] || fail "Repository, branch, and installation directory must not be empty."
[[ -n "${HOME:-}" || -n "${REVMAMAD_DIR:-}" ]] || fail "HOME is unavailable. Set REVMAMAD_DIR to an installation directory."
while [[ "$REPO_DIR" == */ && "$REPO_DIR" != / ]]; do
    REPO_DIR="${REPO_DIR%/}"
done

printf '\n  REVMAMAD v5 beta - MTProto, Telegram WEB + HTTP/SOCKS\n'
if [[ -e "$REPO_DIR" || -L "$REPO_DIR" ]]; then
    [[ -e "$REPO_DIR/.git" ]] || fail "$REPO_DIR already exists but is not a project checkout. Set REVMAMAD_DIR to another directory."
    command -v git >/dev/null 2>&1 || fail "Git is unavailable. Run 'pkg install git' in Termux and retry."
    CURRENT_ORIGIN="$(git -C "$REPO_DIR" remote get-url origin)" || fail "The existing checkout has no origin remote."
    [[ "${CURRENT_ORIGIN%.git}" == "${REPO_URL%.git}" ]] || fail "Existing checkout uses $CURRENT_ORIGIN. Set REVMAMAD_REPO to that repository or choose another REVMAMAD_DIR."
    CURRENT_BRANCH="$(git -C "$REPO_DIR" symbolic-ref --quiet --short HEAD)" || fail "The existing checkout is not on a branch."
    [[ "$CURRENT_BRANCH" == "$REPO_BRANCH" ]] || fail "Existing checkout is on $CURRENT_BRANCH, expected $REPO_BRANCH. Choose another REVMAMAD_DIR or set REVMAMAD_BRANCH."
    TRACKED_CHANGES="$(git -C "$REPO_DIR" status --porcelain --untracked-files=no)" || fail "Could not inspect the existing checkout."
    [[ -z "$TRACKED_CHANGES" ]] || fail "Existing checkout contains tracked local edits. Commit or save those edits before updating."
    EXISTING_CHECKOUT=true
fi

if "$EXISTING_CHECKOUT"; then
    [[ -f "$REPO_DIR/main.py" ]] || fail "This legacy nested checkout needs a separate v5 installation. Choose another REVMAMAD_DIR; the existing application and data are unchanged."
    command -v python >/dev/null 2>&1 || fail "Python is unavailable. Restore the Termux Python package before updating."
    git check-ref-format --branch "$REPO_BRANCH" >/dev/null || fail "Invalid Git branch name: $REPO_BRANCH"
    # A managed runtime may legitimately own dependencies absent from base
    # Python. Let the updater validate that pointer; this guard diagnoses old
    # incomplete fresh installs, which have no managed runtime yet.
    if [[ ! -e "$REPO_DIR/.revmamad/active-runtime.json" && ! -L "$REPO_DIR/.revmamad/active-runtime.json" ]] && ! (cd -- "$REPO_DIR" && check_runtime) >/dev/null 2>&1; then
        RECOVERY_DIR="${REPO_DIR}.recovery"
        RECOVERY_INDEX=1
        while [[ -e "$RECOVERY_DIR" || -L "$RECOVERY_DIR" ]]; do
            ((RECOVERY_INDEX += 1))
            RECOVERY_DIR="${REPO_DIR}.recovery-${RECOVERY_INDEX}"
        done
        printf '\n[x] Existing installation base Python dependencies could not load. Its files and runtime were preserved.\n' >&2
        printf 'Use a separate recovery installation; the existing folder is not overwritten:\n' >&2
        if [[ "${REPO_URL%.git}" == "https://github.com/matinmt3/proxycl" && "$REPO_BRANCH" =~ ^[a-zA-Z0-9._/-]+$ ]]; then
            printf '    REVMAMAD_BRANCH=%q REVMAMAD_DIR=%q bash <(curl -fsSL https://raw.githubusercontent.com/matinmt3/proxycl/%s/install.sh)\n' "$REPO_BRANCH" "$RECOVERY_DIR" "$REPO_BRANCH" >&2
        else
            printf 'Rerun your original installer command with REVMAMAD_DIR=%q, keeping its repository and branch overrides.\n' "$RECOVERY_DIR" >&2
        fi
        exit 1
    fi
    info "Preparing an isolated update; the existing application stays in place..."
    CLONE_DIR="$(mktemp -d -- "${REPO_DIR}.update.XXXXXX")" || fail "Could not create an update staging directory."
    git_network clone --depth 1 --single-branch --branch "$REPO_BRANCH" -- "$REPO_URL" "$CLONE_DIR" || fail "Update preparation failed; the installed application is unchanged."
    [[ -f "$CLONE_DIR/update_bootstrap.py" ]] || fail "This branch has no staged updater; use its documented installer. The existing application is unchanged."
    python "$CLONE_DIR/update_bootstrap.py" "$REPO_DIR" "$REPO_BRANCH" || fail "Update validation failed. The installed version and personal data were preserved."
    cleanup
    CLONE_DIR=""
    cd -- "$REPO_DIR"
    [[ -f launcher.py ]] || fail "The validated update has no launcher. Run 'python main.py update --rollback'."
    exec python launcher.py
fi

info "Updating the Termux package index..."
pkg update -y || fail "Package update failed. Run 'pkg update' in Termux; if the mirror is unreachable, use 'termux-change-repo' and retry."

info "Installing Python, pip, Git, and build tools..."
# termux-exec fixes intercepted interpreter argv allocation during native builds:
# https://github.com/termux/termux-exec-package/commit/8b9af440
pkg install -y python python-pip libexpat git clang make pkg-config termux-exec || fail "Package installation failed. Check the error above and retry."
# A partial Termux upgrade can leave pyexpat linked against missing libexpat symbols.
python -I -c 'import pyexpat' || fail "Termux Python could not load pyexpat. Run 'pkg reinstall python libexpat' in Termux and retry."
git check-ref-format --branch "$REPO_BRANCH" >/dev/null || fail "Invalid Git branch name: $REPO_BRANCH"

if ! "$EXISTING_CHECKOUT"; then
    [[ ! -e "$REPO_DIR" && ! -L "$REPO_DIR" ]] || fail "Installation directory appeared while preparing packages. Rerun to inspect that checkout."
    info "Cloning $REPO_URL ($REPO_BRANCH)..."
    mkdir -p -- "$(dirname -- "$REPO_DIR")" || fail "Could not create the installation parent directory. Check storage space and permissions."
    CLONE_DIR="$(mktemp -d -- "${REPO_DIR}.install.XXXXXX")" || fail "Could not create an installation directory. Check storage space and permissions."
    git_network clone --depth 1 --single-branch --branch "$REPO_BRANCH" -- "$REPO_URL" "$CLONE_DIR" || fail "Clone failed. Check connectivity and confirm the repository and branch are published; rerunning is safe."
fi

APP_SUBDIR=""
if [[ -f "$CLONE_DIR/main.py" && -f "$CLONE_DIR/requirements-lite.txt" ]]; then
    : # Application files are at the repository root.
elif [[ -f "$CLONE_DIR/TelegramProxySelector/main.py" && -f "$CLONE_DIR/TelegramProxySelector/requirements-lite.txt" ]]; then
    APP_SUBDIR="/TelegramProxySelector"
else
    fail "Checkout is missing main.py or requirements-lite.txt in the supported project locations."
fi

# Keep a fresh clone temporary until its dependencies work. A failed pip run
# must not turn the next installation attempt into an already-current update.
(
    cd -- "$CLONE_DIR$APP_SUBDIR"
    # Termux manages pip via python-pip; upgrading pip with pip is unsupported.
    info "Installing lightweight command-line dependencies..."
    python -m pip install --no-input --disable-pip-version-check --timeout 30 --retries 2 -r requirements-lite.txt || fail "Dependency installation failed. Check connectivity to PyPI and the package error above; rerun the installer after fixing it."

    info "Checking command-line dependencies..."
    check_runtime || fail "The command-line dependencies could not load. Check the error above for a missing package or a conflicting Crypto installation."
)

[[ ! -e "$REPO_DIR" && ! -L "$REPO_DIR" ]] || fail "Installation directory appeared while preparing dependencies. Rerun to inspect that checkout."
# --no-clobber also protects a target created after the check above. Some mv
# versions report a skipped move as success, so verify the staging path moved.
mv -T --no-clobber -- "$CLONE_DIR" "$REPO_DIR" || fail "Could not finish the installation. Check storage space and permissions."
[[ ! -d "$CLONE_DIR" ]] || fail "Installation directory appeared before activation; its files were preserved."
CLONE_DIR=""
cd -- "$REPO_DIR$APP_SUBDIR"

info "Installation complete. Next time run:"
printf '    cd %q && python main.py\n' "$PWD"
info "Opening the interactive menu..."
if [[ -f launcher.py ]]; then
    exec python launcher.py
else
    exec python main.py
fi
