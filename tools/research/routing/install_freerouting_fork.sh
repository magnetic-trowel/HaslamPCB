#!/bin/bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Build the magnetic-trowel/freerouting fork and install it where haslam's bridge finds it:
#   $HASLAM_HOME/haslam-freerouting-fork-<sha>/bin/freerouting
# with its own Java runtime (jlink, the modules of the upstream 2.5.0 bundle), so it runs in
# the benchmark sandbox without a system JDK. haslam.route.freerouting runs the build named by
# HASLAM_BRIDGE_FREEROUTING or pinned in $HASLAM_HOME/haslam-freerouting.pin, never the newest install:
# --pin makes this build the pinned one. haslambench's own `freerouting` adapter keeps using the
# upstream release, so the human+Freerouting baseline does not change.
#
#   tools/research/routing/install_freerouting_fork.sh [REF] [SRC_DIR] [--pin]
# REF defaults to origin/master (the control's ref is in bench/freerouting.ref); SRC_DIR to
# $HASLAM_HOME/src/freerouting (cloned if missing). Gradle provisions the JDK 25 toolchain the fork needs; with no
# Java 17+ to start Gradle, a Temurin JDK 25 is downloaded into $HASLAM_HOME/jdk-25. FR_RETRY_WAITS (default
# "30 90 240") are the seconds between build retries.
# Exits non-zero with the reason on stderr when a step fails: a failed Gradle build is never reported as installed.
# SRC_DIR is only read: any git checkout, a linked worktree too, whose HEAD, files and build output stay as they
# are. REF is exported (git archive) into a fresh build folder of this run, removed on exit. The script deletes
# nothing it did not create in this run.
set -euo pipefail
die() { echo "install_freerouting_fork.sh: $*" >&2; exit 1; }
PIN=0
ARGS=()
for a in "$@"; do
  if [ "$a" = "--pin" ]; then PIN=1; else ARGS+=("$a"); fi
done
set -- "${ARGS[@]+"${ARGS[@]}"}"
HASLAM_HOME=${HASLAM_HOME:-$HOME/.cache/haslambench}
REF=${1:-origin/master}
SRC=${2:-$HASLAM_HOME/src/freerouting}
URL=https://github.com/magnetic-trowel/freerouting
MODULES=java.base,java.datatransfer,java.xml,java.prefs,java.desktop,java.logging,java.management,java.net.http,java.transaction.xa,java.sql,jdk.crypto.ec,jdk.management

CREATED=()   # what this run made: the only paths it removes
cleanup() { [ ${#CREATED[@]} = 0 ] || rm -rf "${CREATED[@]}"; }
trap cleanup EXIT
if [ -e "$SRC" ]; then
  # a checkout's own top level (a linked worktree's .git is a file), not a folder inside some other repository
  TOP=$(git -C "$SRC" rev-parse --show-toplevel 2> /dev/null || true)
  [ -n "$TOP" ] && [ "$(cd "$TOP" && pwd -P)" = "$(cd "$SRC" && pwd -P)" ] ||
    die "$SRC exists but is not the top of a git checkout; it is left as it is (give another SRC_DIR)"
else
  # blobless: the full history is ~2.3 GB of old blobs; a checkout fetches only the blobs it needs
  CREATED=("$SRC")
  git clone -q --filter=blob:none "$URL" "$SRC" || { rm -rf "$SRC"; git clone -q "$URL" "$SRC"; } ||
    die "git clone $URL failed (network or proxy?)"
  CREATED=()   # a finished clone is kept for the next run
fi
git -C "$SRC" config remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'
git -C "$SRC" fetch -q --prune origin || die "git fetch in $SRC failed (network or proxy?)"
if [[ $REF =~ ^[0-9a-f]{7,40}$ ]]; then
  # a commit id: git resolves a branch or tag of the same name first, which must not stand in for the commit
  FULL=$(git -C "$SRC" rev-parse -q --verify "$REF^{commit}") && [[ $FULL == "$REF"* ]] ||
    die "$REF names no commit with that id in $SRC (or a branch or tag of that name shadows it)"
  REF=$FULL
fi
FULL=$(git -C "$SRC" rev-parse -q --verify "$REF^{commit}") || die "ref $REF not found in $SRC (fetched from its origin)"
SHA=${FULL:0:7}
DEST=$HASLAM_HOME/haslam-freerouting-fork-$SHA
pin() {
  if [ "$PIN" = 1 ]; then
    echo "$DEST/bin/freerouting" > "$HASLAM_HOME/haslam-freerouting.pin"
    echo "pinned: $DEST/bin/freerouting ($HASLAM_HOME/haslam-freerouting.pin)"
  fi
}
if [ -x "$DEST/bin/freerouting" ]; then
  echo "already installed: $DEST/bin/freerouting"
  pin
  exit 0
fi
# Gradle's wrapper needs a java (17+) to start: JAVA_HOME, else java on PATH, else a JDK 25 in HASLAM_HOME,
# downloaded from Adoptium (Temurin, sha256-checked) on a machine with none: a fresh Ubuntu has no Java
java_major() { { "$1" -version 2>&1 || true; } | sed -n 's/.* version "\([0-9]*\).*/\1/p' | head -1; }
JV=$(command -v java > /dev/null && java_major java || true)
if [ -z "${JAVA_HOME:-}" ] && [ "${JV:-0}" -lt 17 ]; then
  for d in "$HASLAM_HOME"/jdk-25*; do [ -x "$d/bin/java" ] && export JAVA_HOME=$d && break; done
  if [ -z "${JAVA_HOME:-}" ]; then
    case "$(uname -m)" in x86_64) ARCH=x64 ;; aarch64) ARCH=aarch64 ;; *) ARCH=$(uname -m) ;; esac
    read -r JDK_URL JDK_SHA < <(curl -fsSL \
      "https://api.adoptium.net/v3/assets/latest/25/hotspot?os=linux&architecture=$ARCH&image_type=jdk&vendor=eclipse" |
      python3 -c "import json,sys; p=json.load(sys.stdin)[0]['binary']['package']; print(p['link'], p['checksum'])")
    # a fresh folder of this run (jdk-25.*: the loop above finds it next time); a broken one is left as it is
    mkdir -p "$HASLAM_HOME"
    J=$(mktemp -d "$HASLAM_HOME/jdk-25.XXXXXX")
    CREATED=("$J" "$J.tar.gz")   # nothing else is created before this point
    echo "No Java 17+ found: downloading Temurin JDK 25 into $J (~140 MB)"
    curl -fsSL -o "$J.tar.gz" "$JDK_URL"
    echo "$JDK_SHA  $J.tar.gz" | sha256sum -c - > /dev/null
    tar -xzf "$J.tar.gz" -C "$J" --strip-components=1
    rm -f "$J.tar.gz"
    CREATED=()   # installed: kept
    export JAVA_HOME=$J
  fi
fi
# Maven Central and the Gradle/JDK downloads rate-limit shared egress (HTTP 429): retry with backoff, and try
# --offline once a cache exists (a failed attempt may have fetched everything already)
# one worker, no parallel project builds: parallel dependency fetches drew 429s from Maven Central through a
# rate-limited proxy (obd-solar FRICTION.md #9)
# the build runs on REF's files exported into a fresh folder: SRC's worktree, HEAD and build/ are not touched, and
# no jar of another ref can pass for this build; BUILD_REVISION stands in for the `git rev-parse HEAD` of the build
mkdir -p "$HASLAM_HOME"
BUILD=$(mktemp -d "$HASLAM_HOME/freerouting-build-$SHA.XXXXXX") && CREATED+=("$BUILD")
git -C "$SRC" archive --format=tar "$FULL" | tar -xf - -C "$BUILD" || die "git archive of $REF ($SHA) from $SRC failed"
export BUILD_REVISION=$FULL
build() { (cd "$BUILD" && ./gradlew -q --max-workers=1 -Dorg.gradle.parallel=false "$@" executableJar); }
ok=0
for wait in ${FR_RETRY_WAITS:-30 90 240}; do
  if build; then ok=1; break; fi
  if [ -d "${GRADLE_USER_HOME:-$HOME/.gradle}/caches/modules-2" ] && build --offline; then ok=1; break; fi
  echo "gradle build failed (rate limit or network?): retrying in ${wait}s" >&2
  sleep "$wait"
done
if [ "$ok" = 0 ] && ! build; then
  die "Gradle build of $REF ($SHA) failed 4 times, output above; nothing installed. On '429 Too Many Requests' (Maven Central rate limit) wait a few minutes and re-run once: Gradle keeps what it fetched"
fi
JAR=$(ls "$BUILD"/build/libs/*-executable.jar 2>/dev/null | head -1 || true)
[ -n "$JAR" ] || die "Gradle exited 0 but wrote no build/libs/*-executable.jar; nothing installed"
# jlink from a JDK 25: the toolchain gradle provisioned, else JAVA_HOME (gradle uses it when it is 25)
JDK=$( (ls -d "${GRADLE_USER_HOME:-$HOME/.gradle}"/jdks/*25*/ 2>/dev/null || true) | grep -v '\.tar' | head -1 || true)
if [ ! -x "${JDK:-/nonexistent}/bin/jlink" ] && [ -n "${JAVA_HOME:-}" ] \
   && "$JAVA_HOME/bin/java" -version 2>&1 | grep -q 'version "25'; then
  JDK=$JAVA_HOME
fi
[ -x "${JDK:-/nonexistent}/bin/jlink" ] || die "no JDK 25 for jlink (gradle toolchain or JAVA_HOME); nothing installed"
TMP=$(mktemp -d "$DEST.tmp.XXXXXX") && CREATED+=("$TMP")
mkdir -p "$TMP/bin" "$TMP/lib"
# --strip-debug runs objcopy, which a minimal system lacks (it is in binutils); without it only Java's own debug data goes
STRIP=--strip-debug; command -v objcopy > /dev/null || STRIP=--strip-java-debug-attributes
"$JDK/bin/jlink" --add-modules "$MODULES" "$STRIP" --no-header-files --no-man-pages \
  --output "$TMP/lib/runtime"
cp "$JAR" "$TMP/lib/freerouting.jar"
cat > "$TMP/bin/freerouting" <<'EOF'
#!/bin/sh
D=$(cd "$(dirname "$0")/.." && pwd)
exec "$D/lib/runtime/bin/java" $FREEROUTING_JAVA_OPTS -jar "$D/lib/freerouting.jar" "$@"
EOF
chmod +x "$TMP/bin/freerouting"
echo "$SHA $(git -C "$SRC" log -1 --format=%s "$FULL")" > "$TMP/VERSION"
chmod 755 "$TMP"   # mktemp's 700
mv -T "$TMP" "$DEST" || die "could not move the build to $DEST (installed there by another run?)"
"$DEST/bin/freerouting" --help 2>&1 | grep -m1 "Freerouting v" || true
echo "installed: $DEST/bin/freerouting"
pin
