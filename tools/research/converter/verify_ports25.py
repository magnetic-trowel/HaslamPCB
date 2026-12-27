# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a measured port deck against direct simultaneous terminal excitation.

Uses the same sheet mesh. Does not call the interface assembly, solve by
unit columns or use a reduced model. Run on a directory with out.kicad_pcb,
power-model.json in the parent and the pitch-specific coupled receipts.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import math
from haslam.route.power_copper import PowerCopper
from haslam.physics import copper_sheet


def check(board,deck,receipt):
    spec=deck["interface"]
    ports=spec["ports"]
    request=spec["copper_dc"]
    proof=receipt["proof"]["interface"]["copper_dc"]
    from haslam.stage.host_models import checksum
    from haslam.stage.assurance import fill_digest
    if receipt["sha256"]!=checksum(receipt) or proof["terminals"]!=request["terminals"]:
        raise ValueError("changed receipt or port map")
    pc=PowerCopper(str(board),{},log=lambda *_:None)
    if fill_digest(pc.fills)!=receipt["inputs"]["fills"]:
        raise ValueError("changed refilled copper")
    contacts=defaultdict(list)
    nets={}
    for pads in pc.sp.pads_by_fp.values():
        for p in pads:
            if p.kind=="pad" and isinstance(p.owner,tuple) and p.net:
                pin=".".join(map(str,p.owner[:2]))
                contacts[p.net].append((pin,p.geom,p.layers))
                nets[pin]=p.net
    errors=[]
    for sample,pred in zip(request["samples"],proof["samples"],strict=True):
        loads=defaultdict(lambda:defaultdict(float))
        pairs=[]
        for key,i in zip(ports,sample["injection_A"],strict=True):
            terms=request["terminals"][key]
            a,b=terms["feed"]
            c,d=terms["return"]
            pairs.append((a,b,c,d))
            for pin,amps in ((a,i),(b,-i),(c,i),(d,-i)):
                loads[nets[pin]][pin]+=amps
        volts={}
        watts={}
        for net,inj in loads.items():
            scale=math.fsum(max(x,0.) for x in inj.values())
            if not scale:
                volts.update(dict.fromkeys(inj,0.))
                watts[net]=0.
                continue
            result=copper_sheet.evaluate(net,pc.board.tracks,pc.board.vias,contacts[net],
                pc.fills.get(net,{}),inj,dict(pc.sp.tcu),pc.sp.thickness,dict.fromkeys(pc.sp.tcu,0.),
                pitch=proof["pitch_mm"],z=pc.sp.z,electrical_only=True,loss_map=True)
            volts.update({pin:v.real*scale for pin,v in result["pad_V"].items()})
            watts[net]=result["power"]*scale**2
        direct=[volts[a]-volts[b]+volts[c]-volts[d] for a,b,c,d in pairs]
        if watts.keys()!=pred["net_W"].keys():
            raise ValueError("changed conductor set")
        errors.append(dict(max_V=max(abs(a-b) for a,b in zip(direct,pred["drop_V"],strict=True)),
                           max_W=max(abs(p-pred["net_W"][k]) for k,p in watts.items())))
    return errors


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--deck",type=Path)
    a=p.parse_args()
    deck=json.loads((a.deck or a.folder.parent/"power-model.json").read_text())
    results={f.name:check(a.folder/"out.kicad_pcb",deck,json.loads(f.read_text()))
             for f in sorted(a.folder.glob("coupled*.json"))}
    if not results:
        p.error("no coupled receipts")
    print(json.dumps(results,allow_nan=False))
