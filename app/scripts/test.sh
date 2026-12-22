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
# set to (GitHub's have it on). QWENFALL_REDUCE_MOTION=1 runs them the other way.
set -eu
export QWENFALL_REDUCE_MOTION="${QWENFALL_REDUCE_MOTION:-0}"
cd "$(dirname "$0")/.."
CLT_FW=/Library/Developer/CommandLineTools/Library/Developer/Frameworks
CLT_LIB=/Library/Developer/CommandLineTools/Library/Developer/usr/lib
CLT_MACROS=/Library/Developer/CommandLineTools/usr/lib/swift/host/plugins/testing
if [ -d "$CLT_FW/Testing.framework" ] && ! xcrun --show-sdk-platform-path >/dev/null 2>&1; then
  exec swift test \
    -Xswiftc -F -Xswiftc "$CLT_FW" \
    -Xswiftc -plugin-path -Xswiftc "$CLT_MACROS" \
    -Xlinker -rpath -Xlinker "$CLT_FW" \
    -Xlinker -rpath -Xlinker "$CLT_LIB" \
    "$@"
fi
exec swift test "$@"
