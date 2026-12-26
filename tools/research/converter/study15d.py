# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh thermal evolution and reproducible M15c portfolio control."""
from pathlib import Path
import sys
from pipeline15b import search,SPECS

if __name__=='__main__':
    root = Path(sys.argv[1])
    search(SPECS['crossing'],root/'crossing',int(sys.argv[2]),int(sys.argv[3]),
           151507,incremental=sys.argv[4] if len(sys.argv)>4 else 'density')
