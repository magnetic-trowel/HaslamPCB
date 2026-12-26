# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Adapters for qualified topologies. No cached score or seed-specific results."""
from pathlib import Path
from hashlib import sha256
import numpy as np
import shapely as sh

from haslam.optimization import CoverageError
from haslam.physics.fabrication import Process
from haslam.physics.pipeline import Model, Observation
from haslam.board.kicad_file import load
from mount5 import saved_fills


def copper(path):
    result = {}
    for net, layer, shape in saved_fills(path):
        result.setdefault(net,{}).setdefault(layer,[]).append(shape)
    return result


def checked(board, fills):
    """File adapters must solve exactly the candidate supplied by Study."""
    path = Path(board.path)
    digest = sha256(path.read_bytes()).hexdigest()
    if board.to_dict()!=load(board.path).to_dict():
        raise CoverageError("Stale board geometry")
    actual = copper(path)
    def merge(groups):
        return {(n,l):sh.union_all(gs) for n,planes in groups.items() for l,gs in planes.items() if gs}
    a,b = merge(actual),merge(fills)
    if a.keys()!=b.keys() or any(not a[k].equals(b[k]) for k in a):
        raise CoverageError("Stale zone refill")
    return path,digest


def unchanged(path,digest):
    if sha256(path.read_bytes()).hexdigest()!=digest:
        raise CoverageError("Board changed during physical evaluation")


def banked_buck(lines, *, pitch=.2, level='final', options=None, inspect=None):
    """Eight-port banked synchronous buck with saturation and hot copper."""
    from joint5 import Joint
    def solve(board,fills):
        path,digest = checked(board,fills)
        engine = Joint(path,pitch=pitch,**(options or {}))
        for vin in lines:
            r = engine.run(vin,level,capture=True)
            if inspect:
                inspect(engine,r)
            proof = dict(digest=digest,vin=vin,depth=engine.depth,modes=r['modes'],
                         branches=r['branch_rms_A'],temperatures=r['devices_C'],
                         thermal_residual_W=float(r['thermal_balance_W']),
                         iterations=r['iterations'],steps=len(r['traces']))
            if (proof['depth']<2 or proof['steps']<=1 or proof['modes']<1
                    or len(proof['branches'])!=5 or len(proof['temperatures'])!=7):
                raise CoverageError("Incomplete banked buck solve")
            unchanged(path,digest)
            yield Observation(dict(loss_W=r['loss_W'],ripple_V=r['ripple_V'],
                                   pickup_V=r['victim_V'],peak_A=r['peak_A'],
                                   max_C=max(max(r['devices_C'].values()),r['surface'].max())),proof)
    return Model('banked_buck',solve,('loss_W','ripple_V','pickup_V','peak_A','max_C'),
                 ('digest','depth','modes','branches','temperatures','thermal_residual_W','iterations','steps'))


def packaged(model, *, processes=(Process(),), stress=(1.,1.25), steps=1,
             electric_pitch=.135, grant=4<<30, inspect=None, refine_heat=True):
    """Boost or four-switch plant. Joint line/load, thermal and process scenarios."""
    from mesh15g import levels
    from broad15b import simulate
    from noise16i import field
    from interference16j import pickup, score
    from stage15 import operating_cases
    from switch15 import metrics
    if model['kind'] not in ('diode','sync','four'):
        raise ValueError('Unsupported package circuit')
    if not stress or not processes or steps<1 or any(v not in (1.,1.25) for v in stress):
        raise ValueError('Require at least two AC levels and supported stress states')
    def solve(board,fills):
        path,digest = checked(board,fills)
        parts = {f.ref:f.value for f in board.footprints}
        if (not parts.get('U1','').startswith(model['card']['mpn'])
                or parts.get('L1')!=model['magnet']['mpn']):
            raise CoverageError('Package or magnetic component mismatch')
        for process in processes:
            history = []
            for f,stats in levels(path,model,steps=steps,grant=grant,process=process):
                rows = simulate(model,f,stress)
                history.append(dict(faces=f['faces'],cycles=f['cycles'],modes=f['modes'],
                                    loss_W=metrics(rows)['loss_W'],max_C=metrics(rows)['max_C']))
            if len(history)!=steps+1 or history[-1]['faces']<=history[0]['faces']:
                raise CoverageError("AC mesh could not be refined within resource grant")
            thermal = [len(f['thermal'].faces)]
            if refine_heat:
                hottest = max(rows,key=lambda r:r['max_C'])
                parts = [hottest['component_W'][k] for k in f['contacts']]
                f['thermal'] = f['thermal'].refine(f['hot'][1],parts)
                thermal.append(len(f['thermal'].faces))
                if thermal[-1]<=thermal[0]:
                    raise CoverageError('Thermal mesh did not refine')
                f.pop('hot',None)
                rows = simulate(model,f,stress)
            if len(rows)!=len(stress)*len(list(operating_cases(model))):
                raise CoverageError("Operating case lost")
            electro = field(path,electric_pitch,adaptive=True,process=process)
            probe = pickup(path,f,process=process)
            combined,details = score(model,rows,electro,probe)
            if len(details)!=len(rows) or f['modes']<1 or f['cycles']<f['modes']:
                raise CoverageError('Unresolved switching or passive model')
            if inspect:
                inspect(model,f,rows,electro,probe,process)
            for r,q in zip(rows,details,strict=True):
                proof = dict(digest=digest,process=vars(process),refinement=history,thermal_faces=thermal,
                             modes=f['modes'],cycles=f['cycles'],ports=len(f['R']),events=len(r['events']),
                             iterations=r['iterations'],residual_K=r['thermal_residual_C'],
                             frequency_Hz=r['frequency_Hz'],stress=r['stress'],vin=r['vin'],
                             current_A=r['current_A'],ac_W=r['ac_increment_W'],mode=r['mode'],
                             capacitance_nodes=len(electro[0]),electric_V=q['electric_V'],
                             magnetic_V=q['magnetic_V'],return_V=q['ground_V'],edge_s=q['edge_shift_s'])
                if proof['events']<2 or proof['ports']!=5 or proof['iterations']<1:
                    raise CoverageError('Missing transient or thermal feedback')
                unchanged(path,digest)
                yield Observation(dict(loss_W=r['loss_W']+q['aux_W'],ripple_V=r['ripple_V'],max_C=r['max_C'],
                                       peak_A=r['peak_A'],pickup_V=q['noise_V'],edge_s=q['edge_shift_s'],
                                       negative_margin_deg=-q['phase_deg']),proof)
    return Model('packaged_switcher',solve,('loss_W','ripple_V','max_C','peak_A','pickup_V','edge_s',
                 'negative_margin_deg'),('digest','process','refinement','thermal_faces','modes','cycles',
                 'ports','events','iterations','residual_K','ac_W','capacitance_nodes','electric_V',
                 'magnetic_V','return_V','edge_s'))


def battery_buck(request, design, *, order=3, inspect=None, host=None, host_span=1.):
    """Preset 1.8 V devices with reviewed loss surfaces and a discharge curve."""
    from escape18g import ports
    from power18g import scenario,plan,metrics,PARTS
    from project18h import extract_ports
    s = scenario(request,order)
    plan_data = plan(s,design)
    part = PARTS[design['part']]
    drives = ports(part)
    def solve(board,fills):
        terminal_groups=drives
        if host is None:
            path,digest = checked(board,fills)
            parts = {f.ref:f.value for f in board.footprints}
            for ref,key in [('U1','part'),('L1','coil'),('C1','C1'),('C2','C2')]:
                if parts.get(ref)!=design[key]:
                    raise CoverageError('Different BOM at '+ref)
            field = extract_ports(path,drives)
        else:
            from haslam.stage import battery_host
            path=Path(board.path)
            digest=sha256(path.read_bytes()).hexdigest()
            if board.to_dict()!=load(path).to_dict():
                raise CoverageError("Stale host geometry")
            terminal_groups=battery_host.terminal_drives(board,host,drives,design)
            field=battery_host.network(board,fills,terminal_groups,span=host_span)
        # Area and neck are reported by layout, not requested from this provider.
        r = metrics(plan_data,field['R'],field['L'],None,None)
        if inspect:
            inspect(path,terminal_groups,field,r)
        proof = dict(digest=digest,controller=design['part'],coil=design['coil'],
                     efficiency_points=len(part['efficiency_pct']),charges=len(s['states']),
                     loads=s['loads'],battery_h=r['hours'],efficiency=r['efficiency'],
                     copper_W=r['copper_W'],ports=len(terminal_groups))
        if host is not None:
            # The legacy stand-alone study calls the time-average loss
            # battery_W. Preserve its export contract but make the bound
            # board's objective and efficiency definitions unambiguous.
            r=dict(r,battery_loss_W=r["battery_W"])
            output=s["mean"]
            total=output+r["battery_loss_W"]
            proof["profile_energy"]=dict(mean_output_W=output,mean_loss_W=r["battery_loss_W"],
                                         mean_input_W=total,profile_efficiency=output/total,
                                         worst_line_efficiency=r["efficiency"])
            proof["efficiency_definition"]="worst line at profile load weights"
            proof["model_support"]=dict(plan_data["support"],step_supplied="step_s" in request["battery"])
            proof["copper_definition"]="maximum line loss at profile load weights"
            proof.update(boundary=host['boundary'],cell=host['cell'],drives=terminal_groups,
                         excludes=['external supply and load wiring','other host consumption'],
                         field={k:field[k] for k in ('faces','span_mm','residual','kcl')})
        unchanged(path,digest)
        yield Observation({k:r[k] for k in axes},proof)
    axes = ('battery_loss_W' if host is not None else 'battery_W','inverse_hours','ripple_V','loop_H','droop_V','peak_A')
    return Model('battery_buck',solve,axes,('digest','efficiency_points','charges','loads',
                                            'battery_h','efficiency','copper_W','ports'))


def select(deck, *, inspect=None, host_span=1.):
    """Infer the qualified solver from operating data, never from fixture names."""
    from haslam.physics.pipeline import Physics
    from fab11 import BUILDS
    choices = []
    if 'request' in deck and 'design' in deck:
        choices.append(('battery_buck',lambda: battery_buck(deck['request'],deck['design'],inspect=inspect,
                                                          host=deck.get('host'),host_span=host_span)))
    if deck.get('kind') in ('diode','sync','four') and 'card' in deck:
        choices.append(('packaged_switcher',lambda: packaged(deck,processes=BUILDS[:2],inspect=inspect)))
    if 'bank_lines_V' in deck:
        choices.append(('banked_buck',lambda: banked_buck(tuple(deck['bank_lines_V']),inspect=inspect)))
    if len(choices)!=1:
        raise CoverageError("Ambiguous or unsupported converter operating data")
    name, factory = choices[0]
    return Physics((factory(),),(name,))


def qualify_export(path, request, design, metrics):
    """Independently extract the serialized, refilled winner before handing it to a host."""
    from haslam.physics.coverage import SCHEMA
    provider = select(dict(request=request,design=design))
    trace = {}
    result, = provider.solve(load(path),copper(path),trace)
    for axis,value in result.items():
        if not np.isclose(value,metrics[axis],rtol=1e-5,atol=1e-14):
            raise CoverageError("Export disagrees with search on "+axis)
    return dict(schema=SCHEMA,**trace)
