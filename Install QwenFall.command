#!/bin/sh
# Double-click this file. It builds QwenFall on this Mac and opens it: the
# bubble shows up in the menu bar. Nothing to set up.
cd "$(dirname "$0")" || exit 1
if ! xcode-select -p >/dev/null 2>&1; then
  echo "macOS needs Apple's Command Line Tools to build QwenFall."
  echo "Click Install in the window that opens. QwenFall goes on by itself afterwards."
  xcode-select --install >/dev/null 2>&1
  until xcode-select -p >/dev/null 2>&1; do sleep 5; done
fi
if QWENFALL_LOCAL_SIGN=1 scripts/install.sh --open; then
  echo
  echo "QwenFall is in your menu bar. You can close this window."
else
  echo
  echo "Something went wrong. The lines above say what."
  exit 1
fi
