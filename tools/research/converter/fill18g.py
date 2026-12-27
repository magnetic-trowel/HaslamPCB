# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Persistent KiCad Python helper. One instance per placement worker."""
import sys
import json


def main():
    import pcbnew as pcb
    import wx
    wx.DisableAsserts()
    for line in sys.stdin:
        try:
            path,refill = json.loads(line)
            board = pcb.LoadBoard(path)
            if refill:
                pcb.ZONE_FILLER(board).Fill(board.Zones())
                if not pcb.SaveBoard(path,board,True):
                    raise ValueError('fill save')
            board.BuildConnectivity()
            print(json.dumps(board.GetConnectivity().GetUnconnectedCount(False)),flush=True)
            del board
        except Exception as e:
            print(json.dumps(str(e)),flush=True)


if __name__=='__main__':
    main()
