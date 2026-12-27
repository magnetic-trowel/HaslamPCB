#!/bin/bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Install the router haslam.route.external runs, Trouting (MIT), at the reviewed commit, into DEST
# (default $HASLAM_HOME/external-routers).
#   install_trouting.sh [DEST]
# Its C core is compiled in a sandbox without network. Needs git, bwrap, gcc and python3 with pip.
set -euo pipefail
HASLAM_HOME=${HASLAM_HOME:-$HOME/.cache/haslambench}
DEST=$(realpath -m "${1:-$HASLAM_HOME/external-routers}")
TROUTING=e795e70a21d8164bd77679ad5f28bc73c6b7dcf8
box() { bwrap --unshare-all --clearenv --setenv PATH /usr/bin --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --symlink usr/bin /bin --proc /proc --dev /dev --tmpfs /tmp "$@"; }
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST"

if [ ! -d "$DEST/trouting" ]; then
  mkdir "$TMP/tr"
  git clone -q --no-checkout https://github.com/TommyHolt/trouting "$TMP/trgit"
  git -C "$TMP/trgit" archive $TROUTING trouting trouting_kicad.py LICENSE | tar x -C "$TMP/tr"
  python3 -m pip -q install --no-warn-script-location --only-binary :all: --target "$TMP/tr/site" numpy==2.2.6 scipy==1.15.3 shapely==2.1.2
  # its C core is compiled on first import; do that here, so runs can mount it read only
  box --bind "$TMP/tr" /trouting python3 -c "import sys; sys.path[:0] = ['/trouting', '/trouting/site']; import trouting.core"
  echo "$TROUTING" > "$TMP/tr/SOURCE"
  mv "$TMP/tr" "$DEST/trouting"
fi
echo "installed in $DEST"
