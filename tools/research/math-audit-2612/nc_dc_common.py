# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers of the nc_dc_*.py scripts (math audit 2612, haslam.excite.dc): a synthetic board and brief put through
the real dc.plan(), as haslam/tests/test_excite_dc.py's _cell_board_plan does, and a typical corner for
dc.injections(). Prints nothing on its own."""
from types import SimpleNamespace as NS

from haslam.excite import dc as DC
from haslam.excite.beliefs import Param

GND = dict(role="ground")


def build(pads, kind, nets, structures=(), cellI=None, facts=None, elems=(), eta=0.9):
    """(plan, ledger) of pads {ref: [(number, net, pintype, pinfunction)]}, kind {ref: (kind, subtype)}, the brief's
    nets and commutation cells; cellI {cell id: (typ, lo, hi)} is each cell's ledger I_A (default 1, 0.1, 2 A)."""
    fps = [NS(ref=r, uuid=f"u{r}", attrs=[], value="X", lib_id="", fields={},
              pads=[NS(number=n, net=net, pintype=pt, pinfunction=fn, drill=0.0) for n, net, pt, fn in pp])
           for r, pp in pads.items()]
    parts = {f"u{r}": dict(ref=r, kind=k, subtype=s) for r, (k, s) in kind.items()}
    sts = [dict(kind="commutation_cell", switches={}, loop=[], caps=[], **s) for s in structures]
    brief = dict(parts=parts, nets=nets, structures=sts)
    srcs = [NS(name=f"cell:{s['id']}", kind="cell", meta={"cell": s["id"], "eta": eta}) for s in sts]
    P = {f"cell:{s['id']}": {"I": Param(f"cell:{s['id']}", "I_A", *(cellI or {}).get(s["id"], (1.0, 0.1, 2.0)), "A",
                                        "prior", "script")} for s in sts}
    bd = NS(grounds={n for n, d in nets.items() if d.get("role") == "ground"}, circuit=NS(elems=list(elems)))
    return DC.plan(NS(footprints=fps), brief, bd, P, srcs, facts or {}), P


def typical(pl, P, D=None):
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for c, ps in P.items():
        cv[c] = {"I_A": ps["I"].typ, "D": (D or {}).get(c, 0.5)}
    return cv


def checked(pl, cv):
    """Injections at corner cv; raises unless every piece balances and no current is lost."""
    lost = []
    inj = DC.injections(pl, cv, lost)
    bad = DC.imbalance(pl, inj, lost)
    assert not bad, bad
    return inj
