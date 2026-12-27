# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Materialize only the host grants in the selected agreement (KiCad Python)."""
import json
from pathlib import Path
import sys
import pcbnew

board = pcbnew.LoadBoard(sys.argv[1])
spec=json.loads(Path(sys.argv[3]).read_text())
for i,item in enumerate(spec['zones']):
    z = pcbnew.ZONE(board)
    z.SetLayer(board.GetLayerID(item['layer']))
    z.SetNet(board.FindNet(item['net']))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetMinThickness(pcbnew.FromMM(.25))
    z.SetLocalClearance(pcbnew.FromMM(.2))
    z.SetZoneName('feed-spread-'+str(i))
    z.SetAssignedPriority(i+1+max([0]+[v.GetAssignedPriority() for v in board.Zones()]))
    poly = z.Outline()
    poly.NewOutline()
    for x,y in item['outline']:
        poly.Append(pcbnew.FromMM(x),pcbnew.FromMM(y))
    for ring in item['holes']:
        hole = poly.NewHole()
        for x,y in ring:
            poly.Append(pcbnew.FromMM(x),pcbnew.FromMM(y),-1,hole)
    board.Add(z)
for item in spec['vias']:
    v=pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(item['x']),pcbnew.FromMM(item['y'])))
    v.SetWidth(pcbnew.FromMM(item['size']))
    v.SetDrill(pcbnew.FromMM(item['drill']))
    v.SetNet(board.FindNet(item['net']))
    board.Add(v)
pcbnew.SaveBoard(sys.argv[2],board)
