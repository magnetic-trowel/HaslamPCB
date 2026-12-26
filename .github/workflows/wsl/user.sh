#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# An ordinary user of a new Ubuntu (sudo with a password) and their clone in the Linux file system.
set -euo pipefail
uname -r; free -g | sed -n 2p; nproc
useradd -m -s /bin/bash -G sudo maker
echo maker:maker | chpasswd
git config --global --add safe.directory '*'
git clone -q --no-local "$PWD" /home/maker/HaslamPCB
chown -R maker: /home/maker/HaslamPCB
