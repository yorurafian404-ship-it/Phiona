#!/usr/bin/env bash
set -x
cd /c/Phiona/OpenJarvis-desktop-v1.0.2/frontend
npm run build
echo "BUILD_STATIC=$?"
npm run build:tauri
echo "BUILD_DIST=$?"
cd src-tauri
cargo build --release
echo "CARGO=$?"
echo "ALL_DONE"
