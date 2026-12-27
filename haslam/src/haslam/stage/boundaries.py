# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Identify unclosed converter feeds without choosing connector functions."""
from collections import defaultdict, deque
from copy import deepcopy


def candidates(brief, pads, grounds, rail, exclude, sensitive=()):
    """Nearest series chain to each grounded port. A path is a question,
    never evidence of a closed jumper, resistor value or power direction."""
    kinds={p["ref"]:p.get("kind") for p in brief["parts"].values() if not p.get("dnp")}
    graph=defaultdict(lambda:defaultdict(list))
    ports=defaultdict(list)
    for ref,rows in sorted(pads.items()):
        nets={n for _,n,*_ in rows if n}
        if ref in exclude or not nets:
            continue
        kind=kinds.get(ref)
        if kind=="connector" and nets & grounds:
            for number,net,*_ in rows:
                if net and net not in grounds:
                    ports[net].append(ref+"."+number)
        elif len(nets)==2 and not nets & grounds and not nets.intersection(sensitive) and kind in (
                "resistor","fuse","ferrite","thermistor","jumper","diode","inductor"):
            a,b=sorted(nets)
            graph[a][b].append(ref)
            graph[b][a].append(ref)
    seen={rail}
    queue=deque([(rail,[])])
    result=[]
    while queue:
        net,steps=queue.popleft()
        if net in ports:
            result.append(dict(net=net,contacts=sorted(set(ports[net])),steps=steps))
        for other,refs in sorted(graph[net].items()):
            if other not in seen:
                seen.add(other)
                queue.append((other,steps+[dict(net=other,parts=refs)]))
    return result


def feed_gap(cell,feed):
    """A live shared rail does not establish which converter drives it."""
    controllers=cell.get("roles",{}).get("controller",())
    nets=cell["nets"]
    if not nets.get("vin") or not nets.get("vout"):
        return "Identify both converter power rails."
    if feed.get("kind")!="cell":
        return "The current plan does not assign this output to a converter."
    if controllers and feed.get("ref") not in controllers:
        return "A different controller feeds this output. Confirm source selection and sharing."
    return None


def requests(board,path,cells):
    """Replay the evaluator's nominal current plan before generating copper."""
    from haslam.circuit import brief as B
    from haslam.circuit.roles import cells_inverting
    from haslam.excite import dc
    from haslam.excite.beliefs import board_facts
    from haslam.board import pinfacts
    if not cells:
        return {}
    b=deepcopy(board)
    facts=board_facts(None,path)
    pinfacts.apply(b,facts.get("pins"))
    brief=B.build(b,facts=facts or None,inverting=cells_inverting(True))
    _,plan,cv=dc._nominal_plan(b,facts,brief)
    injections=dc.injections(plan,cv)
    out={}
    for cell in cells:
        if cell.get("reason"):
            out[cell["cell"]]=dict(unavailable=cell["reason"])
            continue
        nets=cell["nets"]
        vin,vout=nets.get("vin"),nets.get("vout")
        feed=plan.feeds.get(vout,{})
        gap=feed_gap(cell,feed)
        if gap:
            out[cell["cell"]]=dict(unresolved={"feed":dict(rail=vout,reason=gap,
                planned_source=feed.get("ref"),controllers=cell.get("roles",{}).get("controller",[]))},
                scope="Resolve rail ownership before interpreting load current.")
            continue
        members=feed["cell"].get("parts",())
        questions={}
        if feed.get("flow_external"):
            questions["input"]=dict(rail=vin,fields=["nets.<rail>.source","nets.<rail>.from","nets.<rail>.V_V"],
                reason="Input current enters at the converter. Upstream wiring is unresolved.")
        if not any(t.rsplit(".",1)[0] in members and a for t,a in injections.items()):
            questions["output"]=dict(rail=vout,fields=["nets.<rail>.V_V","parts.<load>.I_A",
                "nets.<downstream>.source","nets.<downstream>.from"],
                reason="No active load current was found for this converter.")
        if questions:
            for row in questions.values():
                row["possible_paths"]=candidates(brief,plan.pads,plan.grounds,row["rail"],members,
                                                 cell.get("sensitive",()))
            out[cell["cell"]]=dict(unresolved=questions,
                scope="Confirm active ports, series parts, parallel current sharing and operating point. "
                      "Candidate paths are connectivity hints only.")
    return out
