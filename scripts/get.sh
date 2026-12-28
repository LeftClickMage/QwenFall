#!/bin/sh
# Download Tantis, build it and open it:
#
#   curl -fsSL https://raw.githubusercontent.com/LeftClickMage/Tantis/main/scripts/get.sh | sh
#
# Everything goes into ~/Tantis (another folder: TANTIS_DIR=/path sh get.sh).
# Run it again to update. It never asks for an administrator password.
set -eu

# All of it in a function, so a download that breaks off halfway runs nothing.
main() {
  REPO="${TANTIS_REPO:-https://github.com/LeftClickMage/Tantis.git}"
  DIR="${TANTIS_DIR:-$HOME/Tantis}"
  fail() { printf '\nerror: %s\n' "$1" >&2; exit 1; }

  [ "$(uname -s)" = Darwin ] || fail "Tantis runs on macOS only."
  [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || fail "Tantis needs macOS 14 or newer (this Mac has $(sw_vers -productVersion))."

  if ! xcode-select -p >/dev/null 2>&1; then
    echo "macOS needs Apple's Command Line Tools to build Tantis."
    echo "Click Install in the window that opens. Tantis goes on by itself afterwards."
    xcode-select --install >/dev/null 2>&1 || true
    until xcode-select -p >/dev/null 2>&1; do sleep 5; done
  fi

  if [ -d "$DIR/.git" ]; then
    [ "$(git -C "$DIR" remote get-url origin 2>/dev/null)" = "$REPO" ] || fail "$DIR is another project. Choose a folder: TANTIS_DIR=/path/to/folder"
    echo "==> updating $DIR"
    git -C "$DIR" pull --quiet --ff-only || fail "$DIR has changes of its own, so it was not updated."
  elif [ -e "$DIR" ]; then
    fail "$DIR is there already and is not Tantis. Choose a folder: TANTIS_DIR=/path/to/folder"
  else
    echo "==> downloading Tantis to $DIR"
    git clone --quiet --depth 1 "$REPO" "$DIR"
  fi

  cd "$DIR"
  # A running copy keeps its old code: it has to be opened again after an update.
  TANTIS_LOCAL_SIGN=1 scripts/install.sh "$@"
  if pgrep -x Tantis >/dev/null 2>&1; then
    echo "Tantis is running: quit it from its menu, then run: open \"$DIR/app/build/Tantis.app\""
  else
    open "$DIR/app/build/Tantis.app"
    echo "Tantis is in your menu bar."
  fi
}

main "$@"
