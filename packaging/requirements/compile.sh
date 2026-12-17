#!/usr/bin/env bash
# Pin the runtime dependencies (extra "npu") for each installer platform.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
UV="${UV:-uv}"
compile() {  # name, uv target platform
  "$UV" pip compile pyproject.toml --extra npu --python-version 3.12 --python-platform "$2" \
    --no-header --no-annotate --generate-hashes -q -o "packaging/requirements/$1.txt"
}
compile linux-x64 x86_64-manylinux_2_35     # glibc 2.35: Ubuntu 22.04 and newer
compile windows-x64 x86_64-pc-windows-msvc
compile macos-arm64 aarch64-apple-darwin
