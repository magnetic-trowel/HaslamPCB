# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# HaslamPCB with KiCad, the pinned Freerouting fork and the Python environments, ready to run:
#   docker run --rm -it -v "$PWD:/work" ghcr.io/magnetic-trowel/haslampcb
# KiCad 10.0.7 is the version the docs and tests are checked on (KICAD_TESTED_VERSIONS in bench/src/haslambench/tools.py).
FROM kicad/kicad:10.0.7
USER root
RUN apt-get update -qq \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      ca-certificates curl git gnupg poppler-utils procps python3-venv unzip \
 && rm -rf /var/lib/apt/lists/*
ENV HASLAM_HOME=/opt/haslam-home
WORKDIR /opt/HaslamPCB
COPY . .
# the router's sources and Gradle's downloads are only needed to build it
RUN bench/scripts/setup.sh --all --kicad auto \
 && rm -rf "$HASLAM_HOME/src" "$HASLAM_HOME"/jdk-* /root/.gradle /root/.cache/pip
VOLUME /work
CMD ["bash"]
