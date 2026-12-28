#!/bin/sh
# Double-click this file. It builds Tantis on this Mac and opens it: the
# bubble shows up in the menu bar. Nothing to set up.
cd "$(dirname "$0")" || exit 1
if ! xcode-select -p >/dev/null 2>&1; then
  echo "macOS needs Apple's Command Line Tools to build Tantis."
  echo "Click Install in the window that opens. Tantis goes on by itself afterwards."
  xcode-select --install >/dev/null 2>&1
  until xcode-select -p >/dev/null 2>&1; do sleep 5; done
fi
if TANTIS_LOCAL_SIGN=1 scripts/install.sh --open; then
  echo
  echo "Tantis is in your menu bar. You can close this window."
else
  echo
  echo "Something went wrong. The lines above say what."
  exit 1
fi
