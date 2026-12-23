# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Import first: puts this checkout's haslam package ahead of any installed one."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]/'haslam/src'
sys.path.insert(0,str(SRC))
