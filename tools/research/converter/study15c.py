# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package-aware route and replay controls."""
from pathlib import Path
import sys
from pipeline15b import search,SPECS

if __name__=='__main__':
    for rail in sys.argv[4:] or ('boost','crossing'):
        search(SPECS[rail],Path(sys.argv[1])/rail,int(sys.argv[2]),int(sys.argv[3]),151507,incremental=True)
