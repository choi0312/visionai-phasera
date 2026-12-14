#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
"${ZIG:-zig}" cc -target wasm32-freestanding -Ofast -msimd128 -nostdlib \
  -Wl,--no-entry -Wl,--export=weights -Wl,--export=feed -Wl,--export=run \
  -Wl,--export-memory -Wl,--strip-all tools/unet.c -o server/data/net.wasm
