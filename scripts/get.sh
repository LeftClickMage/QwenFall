#!/bin/sh
# Download QwenFall, build it and open it:
#
#   curl -fsSL https://raw.githubusercontent.com/LeftClickMage/QwenFall/main/scripts/get.sh | sh
#
# Everything goes into ~/QwenFall (another folder: QWENFALL_DIR=/path sh get.sh).
# Run it again to update. It never asks for an administrator password.
set -eu

# All of it in a function, so a download that breaks off halfway runs nothing.
main() {
  REPO="${QWENFALL_REPO:-https://github.com/LeftClickMage/QwenFall.git}"
  DIR="${QWENFALL_DIR:-$HOME/QwenFall}"
  fail() { printf '\nerror: %s\n' "$1" >&2; exit 1; }

  [ "$(uname -s)" = Darwin ] || fail "QwenFall runs on macOS only."
  [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || fail "QwenFall needs macOS 14 or newer (this Mac has $(sw_vers -productVersion))."

  if ! xcode-select -p >/dev/null 2>&1; then
    echo "macOS needs Apple's Command Line Tools to build QwenFall."
    echo "Click Install in the window that opens. QwenFall goes on by itself afterwards."
    xcode-select --install >/dev/null 2>&1 || true
    until xcode-select -p >/dev/null 2>&1; do sleep 5; done
  fi

  if [ -d "$DIR/.git" ]; then
    [ "$(git -C "$DIR" remote get-url origin 2>/dev/null)" = "$REPO" ] || fail "$DIR is another project. Choose a folder: QWENFALL_DIR=/path/to/folder"
    echo "==> updating $DIR"
    git -C "$DIR" pull --quiet --ff-only || fail "$DIR has changes of its own, so it was not updated."
  elif [ -e "$DIR" ]; then
    fail "$DIR is there already and is not QwenFall. Choose a folder: QWENFALL_DIR=/path/to/folder"
  else
    echo "==> downloading QwenFall to $DIR"
    git clone --quiet --depth 1 "$REPO" "$DIR"
  fi

  cd "$DIR"
  # A running copy keeps its old code: it has to be opened again after an update.
  QWENFALL_LOCAL_SIGN=1 scripts/install.sh "$@"
  if pgrep -x QwenFall >/dev/null 2>&1; then
    echo "QwenFall is running: quit it from its menu, then run: open \"$DIR/app/build/QwenFall.app\""
  else
    open "$DIR/app/build/QwenFall.app"
    echo "QwenFall is in your menu bar."
  fi
}

main "$@"
