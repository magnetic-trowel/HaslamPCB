# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Held-out briefs and routing seeds for profile acceptance."""
import json,sys
from pathlib import Path
from hashlib import sha256


def manifest():
    briefs = []
    for family,kind,lo,hi,out,current in (
            ('stepdown','buck',9,15,3.0,1.2),('stepup','boost',5.5,8.3,12.1,1.1),
            ('transition','buck-boost',8.1,14.9,11.2,1.2)):
        for i,text in enumerate((
                f'Build a nonisolated {kind} from {lo}–{hi} V to {out} V at {current} A. Idle at 0.1 W output for 95% of the time, rated for 5%.',
                f'Input varies from {hi} V down to {lo} V. Need {1000*out:g} mV at {1000*current:g} mA from a nonisolated {kind}. Run at 100 mW for 95% of the time and full load otherwise.')):
            briefs.append(dict(family=family,variant=i,brief=text,scenario=dict(vin_V=[lo,hi],
                               vout_V=out,rated_A=current,idle_W=.1,idle_fraction=.95)))
    for family,text in [('units','Convert 9–19 V to 6 at 1 A.'),
                        ('conflict','One output must be both 2.8 V and 6 V simultaneously.'),
                        ('mandatory','Use a TPS61088 boost alone to convert 15–18 V to 4 V at 1 A.'),
                        ('package','Convert 10–14 V to 4 V at 1 A. Use only a ceramic leadless chip carrier controller.')]:
        briefs.append(dict(family=family,brief=text))
    return dict(briefs=briefs,seeds=[1738811,1738829],baseline='5a8f1f48',
                seconds=dict(boost=150,crossing=180),attempts=256,workers=4,host_factor=1303,buck_per_seed=112,spice_node_pF=20)


if __name__=='__main__':
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    raw = json.dumps(manifest(),sort_keys=True,indent=2).encode()
    with (root/'freeze.json').open('xb') as f:
        f.write(raw)
    print(sha256(raw).hexdigest())
