# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Apply a qualified converter deck to the serialized host, without proxy substitutions."""
import hashlib
import json
import math
from haslam.optimization import CoverageError


def inventory(board):
    return sorted((f.ref,f.lib_id,f.value,p.number,p.net or "")
                  for f in board.footprints for p in f.pads)


def solve(board,fills,deck,*,inspect=None,pitch=.24):
    trace={}
    if "switched_copper" in deck:
        from haslam.physics.pipeline import Physics
        from .switched_loss import model
        if set(deck)-{"switched_copper","interface"}:
            raise CoverageError("ambiguous switched copper deck")
        provider=Physics((model(deck["switched_copper"],pitch),),("switched_copper",))
    else:
        provider=_provider(deck,inspect,pitch)
    rows=provider.solve(board,fills,trace)
    if not trace.get("complete") or not rows or not rows[0]:
        raise CoverageError("missing coupled converter observations")
    if any(row.keys()!=rows[0].keys() or not all(math.isfinite(v) for v in row.values()) for row in rows):
        raise CoverageError("inconsistent coupled converter observations")
    return {"converter."+k:max(float(r[k]) for r in rows) for k in rows[0]},trace


def battery_bound(deck):
    return {"host","design","request"}<=deck.keys()


def extracted_interface(deck):
    return any(k in deck.get("interface",{}) for k in ("copper_dc","thermal_dc"))


def mesh_dependent(deck):
    return battery_bound(deck) or "switched_copper" in deck or extracted_interface(deck)


def _provider(deck,inspect,pitch):
    # The optional converter research package is on PYTHONPATH for qualified runs.
    try:
        from physics19n2 import select
    except ModuleNotFoundError as exc:
        raise CoverageError("Power models require tools/research/converter and tools/research/buck on PYTHONPATH") from exc
    if battery_bound(deck):
        from .battery_host import span_for
        return select(deck,inspect=inspect,host_span=span_for(pitch))
    return select(deck,inspect=inspect)


def required(root):
    return (root/"power-model.json").is_file()


def checksum(receipt):
    """Bind inputs, evidence and observations against partial cache corruption."""
    data={k:receipt[k] for k in ("inputs","axes","proof")}
    return hashlib.sha256(json.dumps(data,allow_nan=False,separators=(",",":"),
                                     default=lambda x:x.item()).encode()).hexdigest()


def read_receipt(path,deck):
    """A truncated, legacy or inconsistent receipt is a cache miss."""
    try:
        row=json.loads(path.read_text())
        if row.get("sha256")!=checksum(row):
            return None
        proof=row["proof"]
        if not row["axes"] or proof.get("complete") is not True:
            return None
        if ("interface" in deck)!=("interface" in proof):
            return None
        if "interface" in deck:
            report=proof["interface"]
            if report.get("complete") is not True or "limits_ok" not in report:
                return None
            if "copper_dc" in deck["interface"]:
                from .host_ports import peak
                dc=report["copper_dc"]
                if (dc["pitch_mm"]!=row["inputs"]["pitch_mm"] or
                        dc["terminals"]!=deck["interface"]["copper_dc"]["terminals"] or
                        report["ports"]!=deck["interface"]["ports"] or
                        row["axes"]["converter.host_drop_V"]!=peak(dc)):
                    return None
            if "thermal_dc" in deck["interface"]:
                from .host_thermal import peak
                thermal=report["thermal_dc"]
                if (thermal["pitch_mm"]!=row["inputs"]["pitch_mm"] or
                        thermal["contacts"]!=deck["interface"]["thermal_dc"]["contacts"] or
                        report["ports"]!=deck["interface"]["ports"] or
                        row["axes"]["converter.host_rise_K"]!=peak(thermal)):
                    return None
        if "switched_copper" in deck:
            event=proof["operators"]["switched_copper"]
            obs,=event["evidence"]["observations"]
            if (event["status"]!="ran" or obs["pitch_mm"]!=row["inputs"]["pitch_mm"] or
                    dict(obs["operating"],cell=obs["cell"])!=deck["switched_copper"] or
                    row["axes"]["converter.return_W"]!=obs["power_W"][obs["ground"]] or
                    row["axes"]["converter.cycle_copper_W"]!=math.fsum(obs["power_W"].values())):
                return None
        if battery_bound(deck):
            event=proof["operators"]["battery_buck"]
            observations=event["evidence"]["observations"]
            if event["status"]!="ran" or not observations or any(
                    o["cell"]!=deck["host"]["cell"] or o["boundary"]!=deck["host"]["boundary"]
                    or not o["excludes"] or not {"span_mm","faces","residual","kcl"}<=o["field"].keys()
                    for o in observations):
                return None
            if "pitch_mm" in row["inputs"] or "converter.battery_loss_W" in row["axes"]:
                from .battery_host import span_for
                if len(observations)!=1:
                    return None
                for o in observations:
                    energy=o["profile_energy"]
                    if (o["field"]["span_mm"]!=span_for(row["inputs"]["pitch_mm"]) or
                            o["field"]["faces"]<=0 or
                            not all(math.isfinite(o["field"][k]) for k in ("residual","kcl")) or
                            o["battery_h"]<=0 or o["copper_W"]<0 or energy["mean_loss_W"]<0 or
                            energy["mean_output_W"]<=0 or not 0<energy["worst_line_efficiency"]<=1 or
                            not math.isclose(o["battery_h"]*row["axes"]["converter.inverse_hours"],1.) or
                            energy["mean_loss_W"]!=row["axes"]["converter.battery_loss_W"] or
                            not math.isclose(energy["mean_input_W"],energy["mean_loss_W"]+energy["mean_output_W"]) or
                            not 0<energy["profile_efficiency"]<=1 or
                            not math.isclose(energy["profile_efficiency"]*energy["mean_input_W"],energy["mean_output_W"])):
                        return None
        return row
    except (FileNotFoundError,KeyError,ValueError,TypeError,AttributeError,CoverageError):
        return None


def measure(root,path,fills,*,pitch=.24):
    from haslam.board.kicad_file import load
    from .population import save
    file=root/"power-model.json"
    if not required(root):
        return {}
    board=load(path)
    if inventory(board)!=inventory(load(root/"in.kicad_pcb")):
        raise CoverageError("converter pin binding changed")
    receipt=path.parent/"coupled.json"
    from .assurance import context,fill_digest
    inputs=dict(context(root,path,hashlib.sha256(path.read_bytes()).hexdigest()),
                fills=fill_digest(fills))
    deck=json.loads(file.read_text())
    kwargs={}
    if mesh_dependent(deck):
        inputs["pitch_mm"]=pitch
        kwargs["pitch"]=pitch
        if pitch!=.24:
            receipt=path.parent/f"coupled-{float(pitch)}.json"
    previous=read_receipt(receipt,deck)
    if previous and previous["inputs"]==inputs:
        return previous["axes"]
    axes,proof=solve(board,fills,deck,**kwargs)
    if "interface" in deck:
        from . import interfaces
        binding=dict(board=board,fills=fills,pitch=pitch) if extracted_interface(deck) else {}
        proof["interface"]=interfaces.evaluate(deck["interface"],**binding)
        if "copper_dc" in proof["interface"]:
            from .host_ports import peak
            axes["converter.host_drop_V"]=peak(proof["interface"]["copper_dc"])
        if "thermal_dc" in proof["interface"]:
            from .host_thermal import peak
            axes["converter.host_rise_K"]=peak(proof["interface"]["thermal_dc"])
        if not proof["interface"]["complete"]:
            raise CoverageError("incomplete host interface evidence")
    row=dict(inputs=inputs,axes=axes,proof=proof)
    row["sha256"]=checksum(row)
    save(receipt,row)
    if (read_receipt(receipt,deck) or {}).get("sha256")!=row["sha256"]:
        raise CoverageError("incomplete coupled converter evidence")
    return axes
