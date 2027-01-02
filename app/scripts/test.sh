#!/bin/sh
# Run the Swift test suite.
#
# With full Xcode, plain `swift test` works. With Command Line Tools only,
# SwiftPM cannot locate swift-testing's Testing.framework for the test runner
# it synthesises, so plain `swift test` builds but runs zero tests. Passing the
# framework path to every target fixes that. Newer Command Line Tools (Swift
# 6.3) also keep the framework's lib_TestingInterop.dylib in a separate lib
# folder, which needs its own rpath. The plugin behind #expect is named as well:
# without that the build finds it only some of the time. Extra arguments go to swift test
# (for example: scripts/test.sh --filter ParserTests).
#
# Animations are tested as they are with Reduce Motion off, whatever this Mac is
# set to (GitHub's have it on). TANTIS_REDUCE_MOTION=1 runs them the other way.
#
# TANTIS_TEST_LIMIT=600 ends a run that takes longer than that many seconds, build
# included, and prints what the main thread of the tests was doing. A test that
# blocks it holds up all the others and says nothing by itself.
set -eu
export TANTIS_REDUCE_MOTION="${TANTIS_REDUCE_MOTION:-0}"
cd "$(dirname "$0")/.."
CLT_FW=/Library/Developer/CommandLineTools/Library/Developer/Frameworks
CLT_LIB=/Library/Developer/CommandLineTools/Library/Developer/usr/lib
CLT_MACROS=/Library/Developer/CommandLineTools/usr/lib/swift/host/plugins/testing
below() { for c in $(pgrep -P "$1"); do echo "$c"; below "$c"; done; }
run() {
  [ -n "${TANTIS_TEST_LIMIT:-}" ] || exec "$@"
  "$@" &
  run=$!
  end=$(($(date +%s) + TANTIS_TEST_LIMIT))
  while kill -0 "$run" 2>/dev/null; do
    if [ "$(date +%s)" -ge "$end" ]; then
      all=$(below "$run")
      # The tests themselves, and not a brain or another helper that a test started.
      last=$(for c in $all; do ps -o pid=,comm= -p "$c"; done | awk '/swiftpm-testing|xctest/ {print $1; exit}')
      echo
      echo "error: the Swift tests did not end within $TANTIS_TEST_LIMIT s. The main thread of process ${last:-?}:"
      [ -z "$last" ] || sample "$last" 3 -mayDie 2>/dev/null | awk '/Call graph/ {on = 1} on && /Thread_/ && ++n == 2 {exit} on' | head -400
      # shellcheck disable=SC2086
      kill -9 $all "$run" 2>/dev/null || true
      exit 124
    fi
    sleep 1
  done
  wait "$run"
}
if [ -d "$CLT_FW/Testing.framework" ] && ! xcrun --show-sdk-platform-path >/dev/null 2>&1; then
  run swift test \
    -Xswiftc -F -Xswiftc "$CLT_FW" \
    -Xswiftc -plugin-path -Xswiftc "$CLT_MACROS" \
    -Xlinker -rpath -Xlinker "$CLT_FW" \
    -Xlinker -rpath -Xlinker "$CLT_LIB" \
    "$@"
  exit
fi
run swift test "$@"
