# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Operating-point copper loss from simultaneous, signed terminal currents."""
import math
from collections import defaultdict

from haslam.optimization import CoverageError
from haslam.physics.pipeline import Model, Observation


def integrate(samples, nets, power):
    """Keep simultaneous flows together. Individual pad RMS has lost their phases."""
    samples = list(samples)
    if not samples or not math.isclose(math.fsum(w for w,_ in samples),1.,abs_tol=1e-12):
        raise CoverageError("invalid switching weights")
    active = set(samples[0][1])
    if not active or not active <= nets.keys():
        raise CoverageError("missing terminal binding")
    losses = defaultdict(float)
    rms2 = defaultdict(float)
    mean = defaultdict(float)
    for weight,flow in samples:
        if not 0 < weight <= 1 or flow.keys()!=active:
            raise CoverageError("inconsistent switching state")
        by_net = defaultdict(dict)
        for pad,amps in flow.items():
            if not math.isfinite(amps):
                raise CoverageError("invalid terminal current")
            by_net[nets[pad]][pad]=amps
            rms2[pad]+=weight*amps**2
            mean[pad]+=weight*amps
        for net,inj in by_net.items():
            source=math.fsum(v for v in inj.values() if v>0)
            sink=-math.fsum(v for v in inj.values() if v<0)
            if not math.isclose(source,sink,rel_tol=1e-9,abs_tol=1e-13):
                raise CoverageError("unbalanced switching current on "+net)
            if max(source,sink)<=1e-13:
                continue
            p=power(net,inj,source)
            if not math.isfinite(p) or p<=0:
                raise CoverageError("invalid sheet dissipation on "+net)
            losses[net]+=weight*p
    return dict(losses),dict(mean),{k:math.sqrt(v) for k,v in rms2.items()}


def model(spec,pitch):
    from . import dispatch,switched_flow
    from haslam.route.power_copper import PowerCopper
    from haslam.physics import copper_sheet
    def solve(board,fills):
        if not isinstance(spec,dict):
            raise CoverageError("invalid switched copper specification")
        options=dict(spec)
        key=options.pop("cell",None)
        cells=[c for c in dispatch.recognize(board) if c["cell"]==key]
        if len(cells)!=1 or cells[0]["reason"]:
            raise CoverageError("unresolved switched copper cell")
        cell=cells[0]
        try:
            samples=list(switched_flow.states(board,cell,**options))
        except (ValueError,TypeError) as exc:
            raise CoverageError(str(exc)) from exc
        pc=PowerCopper(str(board.path),{},log=lambda *a,**kw:None)
        contacts=defaultdict(list)
        nets={}
        for pads in pc.sp.pads_by_fp.values():
            for pad in pads:
                if pad.kind!="pad" or not isinstance(pad.owner,tuple) or not pad.net:
                    continue
                token=f"{pad.owner[0]}.{pad.owner[1]}"
                if token in nets and nets[token]!=pad.net:
                    raise CoverageError("ambiguous pin "+token)
                nets[token]=pad.net
                contacts[pad.net].append((token,pad.geom,pad.layers))
        def power(net,inj,source):
            try:
                r=copper_sheet.evaluate(net,pc.board.tracks,pc.board.vias,contacts[net],
                    fills.get(net,{}),inj,dict(pc.sp.tcu),pc.sp.thickness,
                    dict.fromkeys(pc.sp.tcu,0.),pitch=pitch,z=pc.sp.z,electrical_only=True)
            except copper_sheet.Unsupported as exc:
                raise CoverageError(f"{net}: {exc}") from exc
            return r["power"]*source**2
        losses,mean,rms=integrate(samples,nets,power)
        gnd=cell["nets"]["gnd"]
        if not set(cell["nets"].values())<=losses.keys():
            raise CoverageError("incomplete converter copper coverage")
        yield Observation(dict(cycle_copper_W=math.fsum(losses.values()),return_W=losses[gnd]),
            dict(cell=key,operating=options,pitch_mm=pitch,power_W=losses,ground=gnd,
                 mean_A=mean,rms_A=rms,states=len(samples),
                 assumptions=["ideal CCM","constant load","smoothed source current","resistive copper"],
                 excludes=["bias and divider current","component losses","switching edges",
                           "AC skin and proximity effects","other loads"]))
    return Model("switched_copper",solve,("cycle_copper_W","return_W"),
                 ("cell","operating","pitch_mm","power_W","ground","mean_A","rms_A","states"))
