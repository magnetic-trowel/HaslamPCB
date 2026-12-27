# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Score final re-opened M19b hosts, including the feeds outside the hot loop."""
import json
import sys
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.excite.cellquote import quote_cells
from haslam.physics.copper_sheet import evaluate
from haslam.route.critical_recheck import fills_of, pad_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"llm-design/synth/scripts"))
from size_search import gates


def feeds(board, fills, pitch):
    """DC port-to-port loss at a common comparison point. Shared return uses signed currents."""
    loads = [f.ref for f in board.footprints if f.ref in ("R1","R2")]
    output = .05
    battery = .03
    drive = {"BAT":{"J1.1":battery,"C301.1":-battery},
             "CORE":{"C302.1":output, **{r+".1":-output/len(loads) for r in loads}},
             "GND":{"J1.2":-battery,"C301.2":battery,"C302.2":-output,
                    **{r+".2":output/len(loads) for r in loads}}}
    layers = board.stackup.copper
    result = {}
    for net, amps in drive.items():
        pads = [(f.ref+"."+p.number,pad_poly(f,p),p.layers) for f in board.footprints for p in f.pads if p.net==net]
        sol = evaluate(net, board.tracks, board.vias, pads, fills.get(net,{}), amps,
                       dict(zip(layers,board.stackup.cu_thickness)), 1.6, dict.fromkeys(layers,.001),
                       pitch=pitch, z=dict(zip(layers,[0,1.545])), electrical_only=True, adaptive=True)
        result[net] = sol["power"] * sum(i for i in amps.values() if i>0)**2 * 1e6
    return result


def retained(board, module):
    """Measure survival of the requested track area after finishing, independent of UUIDs."""
    import shapely as sh
    from haslam.module import plan
    expected = plan(board,module,module['anchor']['ref'])
    def copper(lines):
        return sh.union_all([sh.LineString([a,b]).buffer(w/2,quad_segs=16) for a,b,w in lines])
    want = have = 0.
    for n,l in {(t['net'],t['layer']) for t in expected['tracks']}:
        target = copper([(t['a'],t['b'],t['width']) for t in expected['tracks']
                         if (t['net'],t['layer'])==(n,l)])
        routed = copper([(t.start,t.end,t.width) for t in board.tracks if (t.net,t.layer)==(n,l)])
        want += target.area
        have += target.intersection(routed).area
    return have/want


def score(folder):
    host,arm,seed = folder.name.split("-")
    report = gates(folder)
    row = dict(host=host, arm=arm, seed=int(seed), gates=report)
    if not all(ok for ok,_ in report.values()):
        return row
    path = folder/(host+".kicad_pcb")
    drc = json.loads((folder/"eval/drc.json").read_text())
    if any(v.get("severity")=="error" for v in drc.get("schematic_parity",[])):
        raise ValueError("schematic parity error")
    board = load(path)
    fills = fills_of(path)
    status = json.loads((folder/'eval/status.json').read_text())
    if not status['complete']:
        raise ValueError('incomplete physics')
    row["locked"] = [f.ref for f in board.footprints if f.locked]
    row["vias"] = len(board.vias)
    if arm=="module":
        menu = Path(json.loads((folder/"eval/layout_set.json").read_text())["HASLAM_SET"]["stages.stage_modules"])
        row["retained"] = retained(board,json.loads((menu/"buck.module.json").read_text()))
    row['status'] = status['tiers']
    row['cell'], = status['cells']
    if row['cell']['state'] != 'ok':
        raise ValueError('unresolved loop')
    row["coarse_uW"] = feeds(board,fills,.16)
    row["fine_uW"] = feeds(board,fills,.08)
    row["feed_uW"] = sum(row["fine_uW"].values())
    intent = json.loads(path.with_suffix(".haslam_intent.json").read_text())
    row["loop"] = quote_cells(path, intent=intent["facts"], fills=fills, log=lambda *a:None)
    return row


if __name__=="__main__":
    for arg in sys.argv[1:]:
        folder = Path(arg)
        row = score(folder)
        (folder/"score19b.json").write_text(json.dumps(row,indent=2))
        print(folder.name, json.dumps(row)[:610],flush=True)
