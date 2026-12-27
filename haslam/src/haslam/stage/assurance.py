# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate observations, search decisions and supporting evidence for each board."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from . import dispatch, field_search, host_models

BASE_PITCHES=(.32,.24)


@lru_cache(maxsize=1)
def research_digest():
    """Optional converter models currently also import the buck research tools."""
    from importlib.util import find_spec
    spec=find_spec("physics19n2")
    if spec is None or not spec.origin:
        return None
    folder=Path(spec.origin).parent
    h=hashlib.sha256()
    for base in (folder,folder.parent/"buck"):
        # Efficiency surfaces, calibrated part curves and switching decks
        # are model inputs even when the Python sources did not change.
        for path in sorted(p for p in base.rglob("*") if p.suffix in (".py",".json",".csv") and p.is_file()):
            h.update(path.relative_to(folder.parent).as_posix().encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def context(root,path,output):
    root=Path(root)
    deck=root/"power-model.json"
    return dict(host=field_search.fingerprint(root,path,output),
                deck=dispatch.digest(deck) if deck.is_file() else None,
                research=research_digest() if deck.is_file() else None)


def fill_digest(fills):
    """Net, layer and the actual refilled geometry including interior voids."""
    h=hashlib.sha256()
    for net,layers in sorted(fills.items(),key=lambda x:str(x[0])):
        for layer,parts in sorted(layers.items()):
            h.update(json.dumps([net,layer]).encode())
            for polygon in sorted(g.normalize().wkb for g in parts):
                h.update(hashlib.sha256(polygon).digest())
    return h.hexdigest()


def _provenance(row):
    """Distinguish the optimizer's request from the local edit that reached delivery."""
    selection=row.get("selection") or {}
    requested=row.get("requested_focus",selection.get("requested_focus"))
    operator=row.get("operator")
    local=row.get("local")
    mode=((local.get("proposal") or {}).get("mode") if isinstance(local,dict) else None)
    if selection.get("realized_parent",row.get("parent"))!=row.get("parent"):
        raise ValueError("conflicting realized parent")
    if selection.get("requested_focus",requested)!=requested:
        raise ValueError("conflicting requested operator")
    if operator and mode:
        from .population import local_operator
        if operator!=local_operator(row):
            raise ValueError("conflicting realized operator")
    return dict(requested_focus=requested,operator=operator,proposal_mode=mode,
                fallback=(requested!=operator if requested and operator else None))


def physical_loops(cells,selected):
    """Map an ownership claim to the actual commutation cells in the brief."""
    mapping={}
    for c in cells:
        key=c["cell"]
        if key not in selected:
            continue
        legs=c.get("leg_ids",[key])
        if key in mapping or not legs or len(set(legs))!=len(legs):
            raise ValueError("ambiguous specialist loops")
        if c.get("topology")=="buck_boost_4switch" and len(legs)!=2:
            raise ValueError("missing four-switch leg")
        mapping[key]=list(legs)
    if mapping.keys()!=set(selected):
        raise ValueError("selected specialist missing from circuit")
    return mapping


def check_loops(mapping,receipt):
    if not mapping:
        return
    required={tuple(r) for r in receipt["plan"]["required"]}
    for legs in mapping.values():
        for leg in legs:
            if (("hotloop","cell:"+leg) not in required or
                    receipt["observed"].get("hotloop/cell:"+leg,0)<=0):
                raise ValueError("unobserved specialist loop "+leg)


def record(root,records,result):
    root=Path(root)
    coupled=(root/"power-model.json").is_file()
    deck=json.loads((root/"power-model.json").read_text()) if coupled else None
    selected=result.get("representative")
    model_inputs = {name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                    for name in ("power-model.json", "components.json") if (root/name).is_file()}
    members={}
    for row in records:
        tag=row["tag"]
        axes=row.get("axes") or {}
        models=sorted(k for k in axes if k.startswith("converter."))
        levels=result.get("coverage",{}).get(tag,{})
        loops=row.get("physical_loops",{})
        if levels and row.get("selected"):
            if not loops:
                cells=json.loads((root/"dispatch.json").read_text())["cells"]
                loops=physical_loops(cells,row["selected"])
            if set(loops)!=set(row["selected"]):
                raise ValueError("different specialist coverage")
            for sample in (row["coverage"],*levels.values()):
                check_loops(loops,sample)
        evidence=row.get("evidence") or {}
        proof={}
        if models:
            receipt=host_models.read_receipt(root/tag/"coupled.json",deck) if coupled else None
            if not receipt or receipt["axes"]!={k:axes[k] for k in models}:
                raise ValueError("incomplete converter evidence")
            board=root/tag/"out.kicad_pcb"
            current=context(root,board,dispatch.digest(board))
            if any(receipt["inputs"].get(k)!=v for k,v in current.items()):
                raise ValueError("stale converter evidence")
            proof=receipt["proof"]
        operators={k:op.get("status") for k,op in proof.get("operators",{}).items()}
        battery=proof.get("operators",{}).get("battery_buck",{}).get("evidence",{})
        switched=proof.get("operators",{}).get("switched_copper",{}).get("evidence",{})
        cycle_meshes={}
        dc_interface="copper_dc" in proof.get("interface",{})
        thermal_interface="thermal_dc" in proof.get("interface",{})
        converter_meshes={}
        bound_battery=bool(battery and host_models.battery_bound(deck))
        if switched or dc_interface or thermal_interface or bound_battery:
            # Host phase probes at the same pitch all use the same polygon
            # sheet solve. Do not count them as independent refinements.
            for pitch in sorted({float(k.split(":")[0]) for k in levels}):
                step=receipt if pitch==.24 else host_models.read_receipt(root/tag/f"coupled-{pitch}.json",deck)
                if not step or step["inputs"]!=dict(receipt["inputs"],pitch_mm=pitch):
                    raise ValueError("missing or stale copper refinement "+tag)
                cycle_meshes[str(pitch)]=dict(axes=step["axes"],checksum=step["sha256"])
                if bound_battery:
                    observation,=step["proof"]["operators"]["battery_buck"]["evidence"]["observations"]
                    converter_meshes[str(pitch)]=dict(observation["field"],battery_h=observation["battery_h"],
                                                      copper_W=observation["copper_W"],
                                                      profile_energy=observation["profile_energy"])
        boundary=[{k:v for k,v in obs.items() if k in ("boundary","excludes","cell","loads",
                                                        "battery_h","copper_W","charges","ports","field","profile_energy",
                                                        "model_support","efficiency_definition","copper_definition")}
                  for obs in battery.get("observations",[])]
        if levels and (not {str(p) for p in BASE_PITCHES}<=levels.keys() or
                       any(not r.get("complete") for r in levels.values()) or
                       (coupled and not models)):
            raise ValueError("missing finalist coverage "+tag)
        members[tag]=dict(output=row.get("output"),selected=tag==selected,
            retained=row.get("retained",False),local=bool(row.get("local")),
            router=row.get("host_routing"),parent=row.get("parent"),
            spatial_available=row.get("spatial_available",False),
            spatial_poses=row.get("spatial_poses",[]),
            spatial_offers=row.get("spatial_offers",{}),focus=row.get("focus"),
            errors=row.get("errors"),opens=row.get("opens"),
            mechanical=(row.get("mechanical") or {}).get("clear"),
            field=(row.get("field_search") or {}).get("status"),
            selection=row.get("selection"),axes=sorted(axes),**_provenance(row),
            converter_axes=models,operators=operators,battery=boundary,interface=proof.get("interface"),
            switched_copper=switched.get("observations",[]),cycle_meshes=cycle_meshes,
            dc_interface_meshes=sorted(cycle_meshes) if dc_interface else [],
            thermal_interface_meshes=sorted(cycle_meshes) if thermal_interface else [],
            interface_failures=result.get("interface_failures",{}).get(tag,[]),
            battery_meshes=converter_meshes,
            converter_convergence=("mesh sampled" if cycle_meshes else "unchecked") if models else None,
            converter_checksum=receipt["sha256"] if models else None,
            verification_levels=sorted(levels),
            objective_bounds=result.get("bounds",{}).get(tag),
            refinement_confirmed=tag in result.get("confirmed",{}),
            grid_policy=result.get("grid_policy"),
            model_inputs=model_inputs,
            missing_evidence=evidence.get("requests",{}),
            physical_loops=loops,operating=evidence.get("operating",{}),
            unstable=tag in result.get("unstable",()),
            holdout_escapes=sorted(axis for axis,check in result.get("mesh_checks",{}).get(tag,{}).items()
                                   if not check["held_out"]),
            phase_escapes=result.get("phase_checks",{}).get(tag,{}).get("escaped",[]),
            eliminated_by=result.get("eliminated_by",{}).get(tag,[]))
    if selected is not None and (selected not in members or not members[selected]["verification_levels"]):
        raise ValueError("unverified representative")
    if selected and (members[selected]["interface"] or {}).get("limits_ok") is False:
        raise ValueError("supplied host boundary violates a declared interface limit")
    return dict(schema="stage-assurance-v1",coupled_model_requested=coupled,
                components_supplied=(root/"components.json").is_file(),
                representative=selected,selection=result.get("selection"),
                members=members)
