# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Import first: puts this checkout's haslam package ahead of any installed one, and tools/parts within reach."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(REPO/'haslam/src'))
sys.path.append(str(REPO/'tools/parts'))
