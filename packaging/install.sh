#!/bin/sh
# Star Tracker installer for Linux.
#
#   curl -fsSL https://github.com/GitTonda/mkw-star-tracker/releases/latest/download/install.sh | sh
#
# Installs the latest release into ~/.local/share/mkw-star-tracker/versions/<version>,
# adds "Star Tracker" to your app menu and a `star-tracker` command. No root needed,
# except to install missing system packages, which it shows you and asks about first.
#
#   sh install.sh --uninstall     remove the app (your race history is kept)
#   sh install.sh --from DIR      install from a local folder holding the release zip and SHA256SUMS
set -eu

REPO="GitTonda/mkw-star-tracker"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/mkw-star-tracker"
VERSIONS="$DATA/versions"
FROM=""

say() { printf '%s\n' "$*"; }
bold() { printf '\033[1m%s\033[0m\n' "$*"; }
die() { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

ask() {  # ask "question" -> 0 for yes. Works under `curl | sh` by reading the terminal.
    if [ -r /dev/tty ] && [ -w /dev/tty ]; then
        printf '%s [y/N] ' "$1" > /dev/tty
        read -r ans < /dev/tty || ans=""
        case "$ans" in y|Y|yes|YES) return 0 ;; esac
    fi
    return 1
}

uninstall() {
    rm -f "$HOME/.local/bin/star-tracker" \
          "${XDG_DATA_HOME:-$HOME/.local/share}/applications/mkw-star-tracker.desktop" \
          "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps/mkw-star-tracker.png"
    rm -rf "$VERSIONS"
    command -v update-desktop-database >/dev/null 2>&1 && \
        update-desktop-database "${XDG_DATA_HOME:-$HOME/.local/share}/applications" >/dev/null 2>&1 || true
    say "Star Tracker is removed. Your race history and settings are still in $DATA"
    say "and ${XDG_CONFIG_HOME:-$HOME/.config}/mkw-star-tracker (delete those folders to remove them too)."
}

while [ $# -gt 0 ]; do
    case "$1" in
        --uninstall) uninstall; exit 0 ;;
        --from) FROM="$2"; shift ;;
        *) die "Unknown option: $1" ;;
    esac
    shift
done

bold "Installing Star Tracker"

# ---- Python 3.10+ ----
PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "Python 3 isn't installed. Install it with your package manager (it's usually called python3), then run this again."
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Star Tracker needs Python 3.10 or newer; you have $("$PY" -V)."

# ---- system packages ----
has() { "$PY" -c "$1" >/dev/null 2>&1; }
need_tk=0; need_pil=0; need_web=0
has 'import tkinter' || need_tk=1
has 'import PIL.ImageTk' || need_pil=1
has 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("WebKit", "6.0"); from gi.repository import WebKit' || need_web=1

if [ $((need_tk + need_pil + need_web)) -gt 0 ]; then
    pkgs=""; cmd=""
    if command -v pacman >/dev/null 2>&1; then
        [ $need_tk = 1 ] && pkgs="$pkgs tk"; [ $need_pil = 1 ] && pkgs="$pkgs python-pillow"
        [ $need_web = 1 ] && pkgs="$pkgs webkitgtk-6.0 python-gobject"; cmd="sudo pacman -S --needed$pkgs"
    elif command -v apt-get >/dev/null 2>&1; then
        [ $need_tk = 1 ] && pkgs="$pkgs python3-tk"; [ $need_pil = 1 ] && pkgs="$pkgs python3-pil python3-pil.imagetk"
        [ $need_web = 1 ] && pkgs="$pkgs gir1.2-webkit-6.0 python3-gi"; cmd="sudo apt-get install -y$pkgs"
    elif command -v dnf >/dev/null 2>&1; then
        [ $need_tk = 1 ] && pkgs="$pkgs python3-tkinter"; [ $need_pil = 1 ] && pkgs="$pkgs python3-pillow python3-pillow-tk"
        [ $need_web = 1 ] && pkgs="$pkgs webkitgtk6.0 python3-gobject"; cmd="sudo dnf install -y$pkgs"
    elif command -v zypper >/dev/null 2>&1; then
        [ $need_tk = 1 ] && pkgs="$pkgs python3-tk"; [ $need_pil = 1 ] && pkgs="$pkgs python3-Pillow python3-Pillow-tk"
        [ $need_web = 1 ] && pkgs="$pkgs typelib-1_0-WebKit-6_0 python3-gobject"; cmd="sudo zypper install -y$pkgs"
    fi
    say ""
    say "A few system packages would make Star Tracker work best:"
    [ $need_tk = 1 ] && say "  - Tk: needed for the race overlay"
    [ $need_pil = 1 ] && say "  - Pillow: smooth edges on the overlay (optional)"
    [ $need_web = 1 ] && say "  - WebKitGTK: shows the stats in their own window (optional; otherwise your browser is used)"
    if [ -n "$cmd" ]; then
        say "This installs them:"
        say "  $cmd"
        if ask "Run it now?"; then
            sh -c "$cmd" < /dev/tty || say "That didn't finish. Star Tracker will still install; you can run the command later."
        fi
    else
        say "Install them with your package manager, then run this again if anything doesn't work."
    fi
    has 'import tkinter' || say "Without Tk there's no overlay: the stats window still works."
    say ""
fi

# ---- download and check ----
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if [ -n "$FROM" ]; then
    ZIP="$(ls "$FROM"/mkw-star-tracker-*.zip 2>/dev/null | sort -V | tail -n 1)"
    [ -n "$ZIP" ] || die "No mkw-star-tracker-<version>.zip in $FROM"
    NAME="$(basename "$ZIP")"
    cp "$ZIP" "$TMP/$NAME"; cp "$FROM/SHA256SUMS" "$TMP/SHA256SUMS"
else
    command -v curl >/dev/null 2>&1 || die "curl is needed to download Star Tracker."
    TAG="$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest" | sed 's#.*/##')"
    case "$TAG" in v[0-9]*) ;; *) die "Couldn't find the latest release. Check your connection and try again." ;; esac
    NAME="mkw-star-tracker-${TAG#v}.zip"
    say "Downloading Star Tracker ${TAG#v}..."
    curl -fsSL -o "$TMP/$NAME" "https://github.com/$REPO/releases/download/$TAG/$NAME" || die "The download failed. Try again in a minute."
    curl -fsSL -o "$TMP/SHA256SUMS" "https://github.com/$REPO/releases/download/$TAG/SHA256SUMS" || die "The download failed. Try again in a minute."
fi
VERSION="${NAME#mkw-star-tracker-}"; VERSION="${VERSION%.zip}"

WANT="$(awk -v n="$NAME" '{f=$2; sub(/^\*/, "", f); if (f == n) print tolower($1)}' "$TMP/SHA256SUMS")"
if command -v sha256sum >/dev/null 2>&1; then GOT="$(sha256sum "$TMP/$NAME" | cut -d' ' -f1)"
else GOT="$(shasum -a 256 "$TMP/$NAME" | cut -d' ' -f1)"; fi
[ -n "$WANT" ] && [ "$WANT" = "$GOT" ] || die "The download is damaged (checksum mismatch). Nothing was installed."

# ---- unpack (refusing any path that escapes the folder) ----
mkdir -p "$VERSIONS"
DEST="$VERSIONS/$VERSION"
rm -rf "$VERSIONS/.$VERSION.partial"
"$PY" -I - "$TMP/$NAME" "$VERSIONS/.$VERSION.partial" <<'PYEOF'
import os, sys, zipfile
src, dest = sys.argv[1], os.path.realpath(sys.argv[2])
with zipfile.ZipFile(src) as z:
    for name in z.namelist():
        target = os.path.realpath(os.path.join(dest, name))
        if target != dest and not target.startswith(dest + os.sep):
            sys.exit(f"unsafe path in the download: {name}")
    z.extractall(dest)
PYEOF
rm -rf "$DEST"
mv "$VERSIONS/.$VERSION.partial" "$DEST"

# ---- launcher, app-menu entry, version record ----
# Run from inside $DEST: `python -m` looks in the current directory first, so running this
# from a source checkout would otherwise install a launcher for that checkout.
(cd "$DEST" && "$PY" -m mkw_star_tracker install >/dev/null) || die "Couldn't create the launcher."

say ""
bold "Star Tracker $VERSION is installed."
say "Open it from your app menu, or run: star-tracker"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) say "(~/.local/bin isn't on your PATH, so use the app menu, or run $HOME/.local/bin/star-tracker)" ;; esac
say "It updates itself: you'll see a banner in the app when there's a new version."
