# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Apply the generated fixture constraints or a negotiated cluster to a KiCad input."""
import sys
import json
import pcbnew

board=pcbnew.LoadBoard(sys.argv[1])
for ref,(x,y,r) in json.load(open(sys.argv[2])).items():
    part=board.FindFootprintByReference(ref)
    if not part:
        raise ValueError(ref)
    part.SetOrientationDegrees(r)
    part.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x),pcbnew.FromMM(y)))
    part.SetLocked(True)
pcbnew.SaveBoard(sys.argv[3],board)
