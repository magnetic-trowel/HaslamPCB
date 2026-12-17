# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs haslam.physics.width_check (moved into the haslam package; import it from there)."""
import sys

from haslam.physics.width_check import main

if __name__ == "__main__":
    sys.exit(main())
