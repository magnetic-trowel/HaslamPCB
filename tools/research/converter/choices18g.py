# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export an exact, DRC-checked BOM and layout from a saved M18g frontier."""
from pathlib import Path
import json
import sys
from caps18g import capacitor
from audit18g import resolve,read,export_board,register,require


def choices(base,count=1,axis='inverse_hours'):
    register()
    ledger = read(base/'ledger.json')
    front = read(base/'summary.json')['front']
    require(axis in ('inverse_hours','loss_W','ripple_V','area_mm2','peak_A','loop_H','neck_mm'),'unknown objective')
    require(count>0,'positive number of alternatives required')
    front.sort(key=lambda k:resolve(ledger,k)[1]['metrics'][axis])
    dest = base/'selected'
    dest.mkdir(exist_ok=True)
    result = []
    for key in front[:count]:
        b,x = resolve(ledger,key)
        path = dest/(key.replace('|','-').replace('/','-')+'.kicad_pcb')
        export_board(base,path,b,x['design'])
        d = x['design']
        from physics19n2 import qualify_export
        receipt = qualify_export(path,read(base/'input.json')['raw'],d,x['metrics'])
        warnings = []
        if d['part']=='TPS628438DRLR':
            warnings.append('Efficiency and timing transferred from TPS628437.')
        if d['uH']==.47:
            warnings.append('0.47 uH winding DCR and saturation are placeholders.')
        result.append(dict(x,physics=receipt,key=key,board=path.name,warnings=warnings,output_cap=capacitor(d['C2'],1.8)))
    return dict(choices=result,available=len(front),release=False,
                coverage='KiCad connectivity and DRC on export. No per-selection SPICE or measured qualification.',
                uncertainty='Curve endpoints clamp outside plotted voltage. ESR and temperature are separable estimates. '
                            'Area covers placement envelopes only. Ripple uses a charge proxy.',
                assumptions=read(base/'summary.json')['assumptions'],fabrication_mm=read(base/'input.json')['fab_mm'])


if __name__=='__main__':
    print(json.dumps(choices(Path(sys.argv[1]),int(sys.argv[2]),*sys.argv[3:]),indent=2))
