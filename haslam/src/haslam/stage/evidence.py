# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bound partial controller measurements for host excitation."""
import json
import math

UNITS={"f_sw_Hz":"Hz","t_i_s":"s","C_sw_F":"F","R_on_ohm":"ohm","R_sync_ohm":"ohm"}
TABLE_KEYS={"C_sw_F":"c_sw_F","R_on_ohm":"r_on_ohm","R_sync_ohm":"r_sync_ohm"}
OPERATING={"I_A","V_V","D","t_v_s","I_out_A","I_switch_A","V_max_V","R_path_ohm"}
DEVICE_HEAT={"R_on_ohm","R_on_tc_per_K","V_f_V","R_jp"}


def bind(board,doc):
    from .dispatch import recognize
    # Dispatch owns one converter, while excitation operates on the physical
    # legs. A common clock can be supplied once. Each leg's devices and
    # commutation parameters need their own evidence even on the same die.
    cells={}
    for c in recognize(board):
        legs=c.get("leg_ids",[])
        for name in [c["cell"],*legs]:
            cells.setdefault(name,[]).append(c)
    bound={}
    for sid,item in doc.items():
        ref=item["ref"]
        parts=[f for f in board.footprints if f.ref==ref]
        if len(cells.get(sid,()))!=1 or len(parts)!=1:
            raise ValueError("unknown or ambiguous controller evidence")
        cell=cells[sid][0]
        if (ref not in cell["roles"].get("controller",[]) or
                (parts[0].value,parts[0].lib_id)!=(item["value"],item["footprint"])):
            raise ValueError("unmatched controller evidence")
        if not item["facts"]:
            raise ValueError("empty evidence")
        targets=[sid]
        if "leg_ids" in cell and sid==cell["cell"]:
            targets=cell["leg_ids"]
            if (cell.get("reason") or len(targets)!=2 or any(len(cells[t])!=1 for t in targets)
                    or set(item["facts"])!={"f_sw_Hz"}):
                raise ValueError("only a common clock can bind both verified legs")
        for name,r in item["facts"].items():
            vals=[r[k] for k in ("typ","lo","hi")]
            if (name not in UNITS or r["unit"]!=UNITS[name] or
                not all(type(x) in (float,int) and math.isfinite(x) for x in vals)
                or not 0<vals[1]<=vals[0]<=vals[2] or not all(
                    isinstance(r.get(k),str) and r[k].strip() for k in ("source","conditions"))):
                raise ValueError("invalid controller evidence")
            key=TABLE_KEYS.get(name,name)
            for target in targets:
                entries=bound.setdefault(target,{})
                if key in entries:
                    raise ValueError("overlapping controller evidence for "+target)
                entries[key]=(*vals,"bound "+name+" "+r["source"]+" | "+r["conditions"])
    return bound


def controller_document(source, report=None):
    """Read one snapshot for a complete host trial, including absent evidence."""
    from hashlib import sha256
    file=source.with_suffix(".components.json")
    raw=file.read_bytes() if file.is_file() else None
    stamp=sha256(raw).hexdigest() if raw is not None else None
    if report is not None and report.get("components_sha256",stamp)!=stamp:
        raise ValueError("controller evidence changed during layout")
    doc=json.loads(raw) if raw is not None else None
    if raw is not None and (not isinstance(doc,dict) or not doc):
        raise ValueError("missing component evidence")
    return stamp,doc


def inputs(root,path):
    from haslam.board.kicad_file import load
    file=root/"components.json"
    if not file.exists():
        return None
    rows=json.loads(file.read_text())
    if not rows:
        raise ValueError("missing component evidence")
    return bind(load(path),rows)


def receipt(ev,facts):
    used={}
    operating={}
    devices={}
    requests={}
    for row in ev["ledger"]:
        sid=row["subject"]
        is_heat=sid.startswith("heat:") and row["name"] in DEVICE_HEAT
        if not is_heat and not sid.startswith("cell:"):
            continue
        if row["source"]=="prior":
            requests.setdefault(sid,{})[row["name"]]=[row["unit"],row["basis"]]
        if is_heat:
            # A package heat prior must never satisfy controller binding.
            devices.setdefault(sid,{})[row["name"]]=row
            continue
        if row["name"] in UNITS:
            used.setdefault(sid,{})[row["name"]]=row
        if row["name"] in OPERATING:
            operating.setdefault(sid,{})[row["name"]]=row
    for sid,entries in (facts or {}).items():
        for key,(typ,lo,hi,basis) in entries.items():
            if not any(TABLE_KEYS.get(name,name)==key and row["unit"]==UNITS[name]
                       and row["basis"]==basis and (row["typ"],row["lo"],row["hi"])==(typ,lo,hi)
                       for name,row in used.get(sid,{}).items()):
                raise ValueError("unused or overridden component evidence")
    return dict(controllers=used,operating=operating,devices=devices,requests=requests)
