#!/usr/bin/env bash
# Build dist/local-transcriptor_<version>_amd64.deb
#
# The package (~15 MB: the app's wheel, uv and the pinned requirements) installs in
# /opt/local-transcriptor. postinst uses uv to download Python 3.12 and the exact
# dependency versions of packaging/requirements/linux-x64.txt into
# /opt/local-transcriptor/venv (needs internet during installation). Models are downloaded
# per user on first run (~/.local/share/local-transcriptor/models).
#
#   packaging/build-deb.sh            # version from pyproject.toml
#   VERSION=0.2.0 packaging/build-deb.sh
#   MAINTAINER="Name <mail>" packaging/build-deb.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
VERSION="${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)}"
VERSION="${VERSION#v}"
PKG=local-transcriptor
MAINTAINER="${MAINTAINER:-Luis García <16420218+lordlouis@users.noreply.github.com>}"
ARCH=amd64
BUILD="$ROOT/build/deb"
STAGE="$BUILD/${PKG}_${VERSION}_${ARCH}"
OUT="$ROOT/dist"

echo "==> Local Transcriptor $VERSION"
rm -rf "$BUILD"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/local-transcriptor/wheels" "$STAGE/opt/local-transcriptor/bin" "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/scalable/apps" \
         "$STAGE/usr/share/doc/$PKG" "$OUT"

echo "==> Building wheel"
"$PY" -m pip wheel --no-deps --no-build-isolation -q -w "$STAGE/opt/local-transcriptor/wheels" "$ROOT" 2>/dev/null \
  || "$PY" -m pip wheel --no-deps -q -w "$STAGE/opt/local-transcriptor/wheels" "$ROOT"
# setuptools normalizes the dash in the project name to an underscore
WHEEL_PATH="$(ls "$STAGE"/opt/local-transcriptor/wheels/local[_-]transcriptor-*.whl 2>/dev/null | head -n1)"
[[ -n "$WHEEL_PATH" ]] || { echo "error: no wheel was built" >&2; exit 1; }
WHEEL="$(basename "$WHEEL_PATH")"

echo "==> Bundling uv"
"$PY" "$ROOT/packaging/uv.py" linux "$STAGE/opt/local-transcriptor/bin" >/dev/null
install -m644 "$ROOT/packaging/requirements/linux-x64.txt" "$STAGE/opt/local-transcriptor/requirements.txt"

install -m755 "$ROOT/packaging/bin/local-transcriptor" "$STAGE/usr/bin/local-transcriptor"
install -m755 "$ROOT/packaging/bin/local-transcriptor-ctl" "$STAGE/usr/bin/local-transcriptor-ctl"
sed "s|@BIN@/||g" "$ROOT/data/local-transcriptor.desktop" > "$STAGE/usr/share/applications/local-transcriptor.desktop"
install -Dm644 "$ROOT/packaging/debian/70-local-transcriptor.rules" "$STAGE/usr/lib/udev/rules.d/70-local-transcriptor.rules"
install -m644 "$ROOT/data/local-transcriptor.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/local-transcriptor.svg"
install -m644 "$ROOT/README.md" "$STAGE/usr/share/doc/$PKG/README.md"
install -m644 "$ROOT/localtranscriptor/data/THIRD_PARTY.txt" "$STAGE/usr/share/doc/$PKG/THIRD_PARTY.txt"
[[ -f "$ROOT/LICENSE" ]] && install -m644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/$PKG/copyright"

for f in postinst prerm postrm; do
  sed "s|@WHEEL@|$WHEEL|g" "$ROOT/packaging/debian/$f" > "$STAGE/DEBIAN/$f"
  chmod 755 "$STAGE/DEBIAN/$f"
done
SIZE=$(du -sk "$STAGE" --exclude=DEBIAN | cut -f1)
sed -e "s|@VERSION@|$VERSION|" -e "s|@ARCH@|$ARCH|" -e "s|@SIZE@|$SIZE|" -e "s|@MAINTAINER@|$MAINTAINER|" \
    "$ROOT/packaging/debian/control" > "$STAGE/DEBIAN/control"

dpkg-deb --root-owner-group --build "$STAGE" "$OUT/${PKG}_${VERSION}_${ARCH}.deb" >/dev/null
echo "==> $OUT/${PKG}_${VERSION}_${ARCH}.deb"
dpkg-deb --info "$OUT/${PKG}_${VERSION}_${ARCH}.deb" | sed -n '1,20p'
