#!/bin/bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Install the routers haslam.route.external runs, at the reviewed commits, into DEST
# (default $HASLAM_HOME/external-routers): rubberrouter (GPL-3.0), trouting (MIT), freerouting 2.6.0 (GPL-3.0).
#   install_external_routers.sh [DEST]
# Downloads are checked against pinned hashes. RubberRouter is compiled with javac in a sandbox without network, not
# with its Gradle build. Needs git, bwrap, gcc, python3 with pip, and a JDK 25 ($HASLAM_JAVA_HOME or $HASLAM_HOME/jdk-25).
set -euo pipefail
HASLAM_HOME=${HASLAM_HOME:-$HOME/.cache/haslambench}
DEST=$(realpath -m "${1:-$HASLAM_HOME/external-routers}")
JDK=$(realpath "${HASLAM_JAVA_HOME:-$HASLAM_HOME/jdk-25}")
RR=b07ed7e6c4c9774557f0d2020d71d5006b4948a1
TROUTING=e795e70a21d8164bd77679ad5f28bc73c6b7dcf8
MAVEN=https://repo1.maven.org/maven2
get() { curl -fsSL --max-time 300 -o "$2" "$1"; echo "$3  $2" | sha256sum -c --quiet; }
box() { bwrap --unshare-all --clearenv --setenv PATH /usr/bin --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --symlink usr/bin /bin --ro-bind "$JDK" /jdk --proc /proc --dev /dev --tmpfs /tmp "$@"; }
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST"

if [ ! -d "$DEST/freerouting" ]; then
  mkdir "$TMP/fr"
  get https://github.com/freerouting/freerouting/releases/download/v2.6.0/freerouting-2.6.0.jar "$TMP/fr/freerouting-2.6.0.jar" \
    a2929fe37767a71d119f52ac99a1615a9aa2b0538742fa514ddafd72a7785729
  mv "$TMP/fr" "$DEST/freerouting"
fi

if [ ! -d "$DEST/rubberrouter" ]; then
  mkdir "$TMP/rr" "$TMP/rrsrc" "$TMP/classes"
  get $MAVEN/org/locationtech/jts/jts-core/1.20.0/jts-core-1.20.0.jar "$TMP/rr/jts-core-1.20.0.jar" 6a783d8f9dba3d3cf7265435f134402f63c05838aa6cbcc4297ad3a5b2842baf
  get $MAVEN/org/tinfour/TinfourCore/2.2.0/TinfourCore-2.2.0.jar "$TMP/rr/TinfourCore-2.2.0.jar" c40a582eb591a3f335d83995b709772048658e53c9ab846e2b102baf10b02f20
  get $MAVEN/com/google/code/gson/gson/2.13.2/gson-2.13.2.jar "$TMP/rr/gson-2.13.2.jar" dd0ce1b55a3ed2080cb70f9c655850cda86c206862310009dcb5e5c95265a5e0
  git clone -q --no-checkout https://github.com/fjalvingh/topologicalrouter "$TMP/rrgit"
  git -C "$TMP/rrgit" archive $RR src/main LICENSE | tar x -C "$TMP/rrsrc"
  (cd "$TMP/rrsrc" && find src/main/java -name '*.java') > "$TMP/rrsrc/files"
  box --ro-bind "$TMP/rrsrc" /src --ro-bind "$TMP/rr" /deps --bind "$TMP/classes" /classes --chdir /src \
    /jdk/bin/javac -proc:none -nowarn -encoding UTF-8 -cp '/deps/*' -d /classes @files 2> "$TMP/javac.log" || { cat "$TMP/javac.log" >&2; exit 1; }
  cp -r "$TMP/rrsrc/src/main/resources/." "$TMP/classes/"
  "$JDK/bin/jar" cf "$TMP/rr/rr.jar" -C "$TMP/classes" .
  cp "$TMP/rrsrc/LICENSE" "$TMP/rr/"; echo "$RR" > "$TMP/rr/SOURCE"
  mv "$TMP/rr" "$DEST/rubberrouter"
fi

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
