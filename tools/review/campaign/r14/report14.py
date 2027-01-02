# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a local, script-free portfolio index with comparison data and drawing links."""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from html import escape
from itertools import groupby
from pathlib import Path
import os
import re
from urllib.parse import unquote

from compare14 import LARGE, PRIMARY, SMALL, planned
from options14 import SEEDS


def rows(f):
    with f.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def table(headers,body):
    cells="".join("<th>"+escape(str(x))+"</th>" for x in headers)
    lines=["<tr>"+"".join(f"<td>{v}</td>" for v in row)+"</tr>" for row in body]
    return (f'<div class="wide"><table><thead><tr>{cells}</tr></thead><tbody>'+
            "".join(lines)+"</tbody></table></div>")


def link(target,title):
    return f'<a href="{escape(target,quote=True)}">{escape(title)}</a>'


def numbers(data,method,boards):
    return sum(any(data[b,str(s),a] for a in PRIMARY[method])
               for b in boards for s in SEEDS)


def result(gates):
    data={}
    for r in gates:
        if r["group"]!="primary":
            raise ValueError("unrelated gate")
        key=r["board"],r["seed"],r["arm"]
        if key in data:
            raise ValueError("duplicate trial")
        data[key]=r["strict"]=="True"
    if len(data)!=6*len(SEEDS)*len(SMALL|LARGE):
        raise ValueError("incomplete schedule")
    return data


def overview(directory,gates,rounds):
    data=result(gates)
    cases=[]
    for subset,title in [(SMALL,"Simple"),(LARGE,"Complex"),(LARGE|SMALL,"All circuits")]:
        n=len(subset)*len(SEEDS)
        counts=[numbers(data,k,subset) for k in PRIMARY]
        cases.append([title,*[f"<b>{v} / {n}</b>" for v in counts]])
    yield table(["At least one valid PCB","Astra","R13","R14"],cases)
    costs=[]
    for r in rounds:
        if r["method"] in PRIMARY and r["scope"]=="all" and r["opportunities"]=="2":
            costs.append([r["method"],str(r["calls"]),f'{int(r["gross"]):,}',
                          f'{float(r["typical_s"]):.0f} s',f'{float(r["mean_s"]):.0f} s',
                          f'{int(r["peak_KiB"])/1024:.0f} MiB'])
    if len(costs)!=3:
        raise ValueError("missing costs")
    yield table(["Two attempts","Calls charged","Tokens charged","Median per start",
                 "Mean per start","Peak stage memory"],costs)
    yield """<p>Each method gets two native opportunities from the same blank and
    the same first model response. The same router draws traces in all arms.
    A revision sees only its own feedback. Retain the first layout.
    The 24 starts cover eight circuits with three starts per circuit.
    These are equal opportunities, with different elapsed cost. Counts include
    cached inputs, shared calls and identical work charged to each arm.
    Per-start times sum the model and local stages, including waits.
    The independent field assay is separate. Human effort is unknown.</p>"""
    display=[]
    for b in sorted(SMALL)+sorted(LARGE):
        counts=[numbers(data,k,[b]) for k in PRIMARY]
        items=[]
        for stage,label in [("both","Both"),("first","First"),("second","Revision"),("independent","Ablations")]:
            route=f"{stage}-{b}/gallery/index.html"
            if (directory/route).is_file():
                items.append(link(route,label))
        display.append([b.title(),"simple" if b in SMALL else "complex",*counts,
                        " · ".join(items) or "Pending"])
    yield "<h2>Board comparisons</h2>"
    yield table(["Circuit","Size group","Astra","R13","R14","Native views and ranges"],display)
    yield """<p>Counts show valid layouts in three starts. Each gallery links the
    saved board views and probe ranges. The published human layout is the same
    reference across starts. An as-saved comparison can carry useful physical
    information even when the refill changes. It never counts as a strict win.
    Native checks, independent pad connectivity, mechanics and unchanged
    refill all precede the field comparison.</p>"""


def introduction(directory):
    parts=[("#boards","Boards and costs"),("#methods","Which steps helped"),
           ("#measurements","Measurement leaders"),("#pictures","Drawings"),
           ("#assumptions","Assumptions"),("#evidence","Evidence")]
    if (directory/"data/comparison/axes.csv").is_file():
        parts.insert(2,("#consistency","Repeatability"))
    if (directory/"data/identified/summary.csv").is_file():
        parts.insert(2,("#identified","Choosing a layout"))
    if (directory/"data/human/decisions.csv").is_file() and (directory/"data/human/slots.csv").is_file():
        parts.insert(3,("#human","Human controls"))
    if (directory/"data/common/geometry.csv").is_file():
        parts.insert(4,("#return","Shared returns"))
    if (directory/"data/post-edit/cases.csv").is_file():
        parts.insert(3,("#routed","Copper edits"))
    if (directory/"data/thermal/author/pairs.csv").is_file():
        parts.insert(4,("#heating","Thermal checks"))
    yield "<nav>"+" &nbsp; · &nbsp; ".join(link(url,name) for url,name in parts)+"</nav>"
    release="0.12.8" if (directory/"review-pcb-0.12.8.zip").is_file() else "0.12.7"
    skill=f"review-pcb-{release}.zip"
    demo=f"haslam-review-{release}.zip"
    if (directory/skill).is_file() and (directory/demo).is_file():
        yield ('<p>'+link(skill,"Offline skill "+release)+' &nbsp; · &nbsp; '+
              link(demo,"Python wheel and examples")+' &nbsp; · &nbsp; '+
              link("SHA256SUMS","Archive checksums")+'</p>')
        if (directory/f"readback-examples-{release}.zip").is_file():
            yield ('<p>'+link(f"readback-examples-{release}.zip","Try two saved replies with Python alone")+
                   '. Unpack beside the skill and open readback/README.md. The Lights case '
                   'shows a choice between loss and coupling. The Rails case shows a refusal.</p>')
    yield """<p>The shared host supplies routing and plane defaults to all
    three AI methods. Astra 6.3 supplies component placement. The assisted
    methods can keep it, adjust it or propose a different placement.
    A separate study lets the model edit an existing route directly.</p>"""



def findings(directory,gates,partial):
    samples=(("sockets","Sockets","Simple","R14 saves copper loss. Astra has the lower drive inductance."),
             ("alternative-rails","Rails","Complex","R14 saves copper loss. R13 shortens the electrical loop."),
             ("chime-fields","Chime","Four layers","Astra limits pickup. Both aided methods share a lower-loss drawing in a supplemental check."),
             ("routed-lights","Lights","Routed edit","The shared copper edit lowers loss and increases receiver coupling."))
    path=directory/"data/comparison/axes.csv"
    if partial and (not path.is_file() or
                    any(not (directory/f"shortlist/{s}.png").is_file() for s,*_ in samples)):
        return
    axes=rows(path)
    data=result(gates)
    n=len(SMALL|LARGE)*len(SEEDS)
    main={k:numbers(data,k,SMALL|LARGE) for k in PRIMARY}
    def count(against,axis):
        a=[v for v in axes if v["phase"]=="both" and v["left"]=="R14" and
           v["right"]==against and v["axis"].split("/")[0]==axis]
        if len(a)!=n or len({(v["board"],v["seed"]) for v in a})!=n:
            if partial:
                return None
            raise ValueError("incomplete overview comparison")
        return Counter(v["decision"] for v in a)
    loss=count("Astra","dc_W")
    transfer=count("R13","copper_mutual_H")
    if not loss or not transfer:
        return
    yield (f'<p class="takeaway"><b>R14 routed {main["R14"]} of {n} starts.</b> '
           f'R13 reached {main["R13"]} and unaided Astra reached {main["Astra"]} with '
           'the same router. The extra R14 success did not repeat. '
           f'Against Astra, R14 had lower copper loss in {loss["lower"]} starts and higher '
           f'loss in {loss["higher"]}. The other {n-loss["higher"]-loss["lower"]} '
           'had no clear comparison. R13 had lower magnetic transfer than R14 in '
           f'{transfer["higher"]} starts, with {transfer["lower"]} the other way around. '
           'Only Sockets had a matched primary copper-loss comparison with a strict human reference.</p>')
    yield '<div class="choices">'
    for slug,board,band,desc in samples:
        name=f"shortlist/{slug}.png"
        yield (f'<a href="{name}"><img alt="" src="{name}"><small>{band}</small>'
               f'<b>{board}</b><span>{escape(desc)}</span></a>')
    yield '</div>'


def image_block(name,title):
    href="shortlist/"+name+".png"
    return (f'<a class="figure" href="{href}"><img alt="{escape(title)}" '
            f'loading="lazy" src="{href}"></a>')


def assumptions():
    from options14 import read
    folder=Path(__file__).resolve().parent
    tests=read(folder/"terminals14.json")
    sources=read(folder/"sources14.json")
    if {s["name"] for s in tests.values()}!=SMALL|LARGE:
        raise ValueError("incomplete fixtures")
    yield '<h2 id="assumptions">What each circuit tests</h2>'
    yield """<p>Currents are simultaneous prescribed paths. Listed component power
    enters the laminate as heat. Each transient uses a separate idealized
    current loop. A one-volt charge test drives the indicated source with
    other conductors clamped. The pickup estimates do not include a
    receiver impedance or the component transfer function.</p>"""
    display=[]
    for item in tests.values():
        loop,=item["loops"].values()
        b=item["name"]
        src,=sources[b]["sources"]
        victim,=src["victims"]
        display.append([b.title(),", ".join(f'{p[0]*1000:g}' for p in item["paths"]),
            f'{sum(item["watts"].values())*1000:g}',f'{loop["current_A"]*1000:g}',
            f'{loop["di_dt_A_per_s"]/1e6:g}',escape(src["net"]+" → "+victim),
            escape(" to ".join(item["sense"]["reference"]))])
    yield table(["Circuit","Load paths (mA)","Heat (mW)","Step (mA)","Slew (A/µs)",
                 "Charge probe","Reference pins"],display)
    yield "<details><summary>Fixed roles, drive and receiver paths</summary>"
    for item in tests.values():
        loop,=item["loops"].values()
        links="".join("<br>"+label+" &nbsp; "+escape(" → ".join(loop[name])) for label,name in
                      (("Drive","drive"),("Receiver","receiver")))
        yield "<p><b>"+item["name"].title()+"</b> &nbsp; "+escape(item["test"])+links+"</p>"
    yield "</details>"
    yield """<p>Physical loss is loaded copper I²R, excluding component loss.
    Loop L and mutual use DC current distributions and copper-only magnetic
    partial inductance. The transfer table gives signed magnetic and shared
    impedance terms at the stated current and slope. Signs depend on the
    orientation of the named path. Do not add these magnitudes as a noise
    prediction. Victim capacitance and exterior charge probe different risks.</p>"""


def sensitivity(data):
    yield "<h2>Which layouts would we lose by ignoring electric coupling?</h2>"
    yield """<p>The original nine quantities include magnetic transfer and
    temperature. In a separate check, retain a potentially dominated layout
    unless the alternative is also no worse on every source, exterior
    and individual receiver capacitance, under both panel conventions.
    Require two common field grids, matching electrode support, and all
    strict generated candidates. Count aliases once per study and start.
    The heat sensitivity rows also span the independent heat-contact
    calculations, including split meshes. They cannot qualify a held
    primary decision.</p>"""
    body=[]
    for kind,label in (("blank","Blank"),("edit","Draft")):
        for scenario,title in (("primary","Original heat"),("union","Heat sensitivity")):
            rows=[r for r in data if r["view"]=="generated" and r["support"]=="paired"
                  and r["kind"]==kind and r["thermal"]==scenario]
            known=[r for r in rows if r["status"]=="graded"]
            if not rows:
                continue
            keys=("distinct","nine_wins","opposite","confirmed","nine_survivors","charge_survivors")
            entries=[sum(int(v[k]) for v in known) if known else "—" for k in keys]
            body.append([label,title,f"{len(known)} / {len(rows)}",*entries])
    yield table(["Start","Heat","Graded menus","Layouts","Nine-axis wins",
                 "Opposing charge","Wins left","Survivors before","Survivors after"],body)
    yield """<p>Wins are comparisons of distinct layout pairs. A resolved
    opposing change requires both panel conventions to agree. Disagreement
    and interval overlap also prevent removal. Survivor counts measure
    distinct layouts. A large count does not imply equal performance.</p>"""
    yield '<p>'+" · ".join(link("data/pareto/"+k+".csv",t) for k,t in
         (("menus","All decisions"),("witnesses","Opposing quantities"),
          ("alternatives","Actual layouts")))+"</p>"


def preservation(rows):
    yield "<h2>Did the offline review keep those alternatives?</h2>"
    yield """<p>Use only the actual layouts the client received. The blank
    menu includes a strict human reference where applicable. For drafts
    both clients received identical R14 edit menus. Count a saved layout
    once. A refusal or missing grade earns no credit. A complete menu with
    no removals does not demonstrate effective pruning.</p>"""
    body=[]
    for k,name in [("blank","Blank"),("edit","Draft")]:
        for v in sorted({t["version"] for t in rows if t["kind"]==k}):
            a=[r for r in rows if r["kind"]==k and r["version"]==v]
            for scenario,title in (("primary","Original heat"),("union","Heat sensitivity")):
                trials=[r for r in a if r["thermal"]==scenario]
                if not trials:
                    continue
                graded=[r for r in trials if r["status"]=="graded"]
                body.append([name,v,title,len(trials),sum(r["status"]=="held" for r in trials),
                    len(graded),*[sum(int(r[col]) for r in graded) if graded else "—"
                    for col in ("distinct","removed","survivors","preserved","lost")]])
    yield table(["Start","Client","Heat","Menus","Held by client","Graded","Layouts",
                 "Pruned","Survivors","Kept","Lost"],body)
    yield "<p>"+link("data/pareto/client.csv","Matched review decisions")+"</p>"


def joint(data):
    yield "<h2>When can one drawing improve both objectives?</h2>"
    yield """<p>Each first-column win requires one actual R14 layout to beat every
    qualified alternative from the other method on both copper loss and the
    second quantity. The reverse uses the same rule. A pair of different
    layouts achieving the two minima cannot earn this win. Separate includes
    such split outcomes and crossed directions. Unresolved includes shared
    geometry. Results compare the two opportunities on the same circuit and
    start. These rows describe different questions about the same designs.</p>"""
    for arm,label in (("Astra","Astra"),("R13","R13"),("human","strict human"),
                      ("as_saved","as-saved human, mechanical pass")):
        lookup={r["axis_pair"]:r for r in data if r["scale"]=="all" and
                r["left"]=="R14" and r["right"]==arm}
        body=[]
        for k,name in [("max_drop_V","Voltage drop"),("concentration_A_mm2","Current crowding"),
                       ("loop_H","Loop inductance"),("copper_mutual_H","Magnetic transfer"),
                       ("sense_V","Sense error"),("victim_F","Clamped victim"),
                       ("world_F","Exterior charge"),("thermal_rise_K","Board rise")]:
            selected=lookup.get("+".join(sorted(("dc_W",k))))
            if not selected:
                continue
            def total(*keys):
                return sum(int(selected["result_"+a]) for a in keys)
            row=[total("left"),total("right"),total("left_separate_copies","right_separate_copies","crossed"),
                 total("unresolved","same"),total("missing"),total("no_pair")]
            if sum(row)!=int(selected["starts"]):
                raise ValueError("unmatched paired physical evidence")
            body.append([name,*row])
        if body:
            yield "<h3>R14 against "+escape(label)+"</h3>"
            yield table(["Loss and…","R14","Other","Separate","Unresolved","Missing","No pair"],body)
    yield "<p>"+link("data/joint/paired.csv","All pairs, axes and winning drawing identities")+"</p>"


def review_accuracy(data):
    yield "<h2>How often did the portable screen point the right way?</h2>"
    yield """<p>The offline comparison reads the same native copies as the
    referee. Compare directions only when both intervals separate and all
    required reference methods agree. A portable-only direction needs
    checking. A reference-only direction represents missed information.
    One menu contributes many dependent pairs, so these are diagnostic
    counts rather than independent trials.</p>"""
    labels={"blank":"Blank R14","0.11.0":"Draft R13","0.12.4":"Draft R14"}
    body=[]
    for x in data:
        if x["scope"]!="observed" or x["axis"]!="all":
            continue
        name=labels[x["dataset"]]
        body.append([name,*[x[t] for t in ("agree","opposite","reference_only","screen_only",
                     "neither","models_differ","missing","held")]])
    yield table(["Screen","Agree","Reverse","Referee only","Portable only","Neither",
                 "Models differ","Missing","Held"],body)
    details=[("dc_W","Copper loss"),("max_drop_V","Voltage drop"),("concentration_A_mm2","Crowding"),
           ("loop_H","Drive loop"),("copper_mutual_H","Magnetic transfer"),("shared_ohm","Shared return"),
           ("sense_V","Sensing"),("victim_F","Clamped victim"),("world_F","Exterior charge")]
    for k in ("blank","0.11.0","0.12.4"):
        sample={v["axis"]:v for v in data if v["dataset"]==k and v["scope"]=="observed"}
        if not sample:
            continue
        body=[]
        for axis,label in details:
            if axis in sample:
                r=sample[axis]
                body.append([label,*[r[t] for t in ("agree","opposite","reference_only","screen_only",
                                                   "relative_n")],
                             f'{float(r["mid_abs_pct"]):.2f}%' if r["mid_abs_pct"] else "—"])
        yield "<h3>"+labels[k]+"</h3>"
        yield table(["Measurement","Agree","Reverse","Referee only","Portable only",
                     "Magnitudes","Median absolute % error"],body)
    yield """<p>Magnitude errors use midpoints of readable intervals and the
    declared representative field calculation, excluding zero denominators.
    A small reference value can produce a large percent error. These
    estimates omit package and operating effects beyond the declared tests.</p>"""


def reading(data):
    yield "<h2>Reading the final package's saved comparisons</h2>"
    yield """<p>The same saved menus were replayed with the delivered client.
    An author can inspect a short summary and a selected comparison without
    running a field solver again. Byte counts use compact JSON. They do not
    measure model tokens. A singleton has no alternatives to review.</p>"""
    body=[]
    for k,label in (("blank","Blank"),("edit","Draft")):
        sub=[v for v in data if v["kind"]==k and v["status"]!="unopposed"]
        if not sub:
            continue
        def n(field):
            return sum(int(r[field]) for r in sub)
        body.append([label,len(sub),sum(r["status"]=="held" for r in sub),n("layouts"),
                     f'{n("report_bytes"):,}',f'{n("handoff_bytes"):,}',
                     f'{(1-n("handoff_bytes")/n("report_bytes"))*100:.1f}%'])
    yield table(["Workflow","Menus","Held","Layout reads","Full bytes","Handoff bytes","Reduction"],body)


def run_cost(data):
    yield "<h2>Time to recheck identical routed drafts</h2>"
    yield """<p>Interleaved one client at a time with the same native
    evidence and charge requests. These are screening costs on this machine,
    separate from design, authoring and the independent field referee.
    A hold consumes time and cannot win. Memory is the highest individual
    reader process in the matched batch.</p>"""
    body=[]
    for id in ("0.11.0","0.12.4"):
        rows={r["measure"]:r for r in data if r["version"]==id}
        if not rows:
            continue
        first=rows["wall_s"]
        body.append([id,first["menus"],first["screened"],first["held"],first["failed"],
                     f'{float(first["median"]):.1f}',f'{float(rows["cpu_s"]["median"]):.1f}',
                     f'{float(rows["rss_KiB"]["maximum"])/1024:.0f}'])
    yield table(["Client","Menus","Screened","Held","Failed","Median s","Median CPU s","Peak MiB"],body)


def decision_counts(records, field, keys):
    numbers=Counter(v[field] for v in records)
    if set(numbers)-set(keys):
        raise ValueError("unknown "+field+" in report")
    return [numbers[k] for k in keys]


def distinct_feedback(data,plan):
    """Do not count a single receiver and its identical sum twice."""
    alias={}
    for board,config in plan.items():
        for source in config["sources"]:
            victims=source["victims"]
            if len(victims)==1:
                net=source["net"]
                alias[board,"victims_F/"+net]="victim_F/"+net+"/"+victims[0]
    rows={}
    for r in data:
        key=r["board"],r["seed"],r["phase"],r["axis"]
        if key in rows:
            raise ValueError("duplicate feedback row")
        rows[key]=r
    for (board,seed,phase,axis),r in rows.items():
        single=alias.get((board,axis))
        if not single:
            yield r
            continue
        if rows.get((board,seed,phase,single))!=dict(r,axis=single):
            raise ValueError("single receiver and receiver sum disagree")


def duplicated_feedback(data):
    plan=json.loads(Path(__file__).with_name("sources14.json").read_bytes())
    data=list(distinct_feedback(data,plan))
    yield "<h2>Does the advice still help on another model response?</h2>"
    yield """<p>In a separate experiment the first placement was identical
    before each revision. Two new answers received the original feedback,
    two received the additional route and alternative-placement hints.
    Compare every hinted drawing to both controls. A consistent direction
    needs four agreements on the same circuit, start and probe.
    A reversal shows benefit and harm on different repetitions.
    Intermittent means at least one clear result and no opposing result
    or missing data. Incomplete includes missing drawings. The retained
    comparison keeps the initial layout available to both methods.
    The summary counts a single receiver and its identical sum only once.
    Raw registered decisions include both. The different quantities on
    the same design are dependent.</p>"""
    body=[]
    flags=("lower","higher","reversal","intermittent","unseparated","incomplete")
    probes=(("dc_W","Copper"),("copper_mutual_H","Magnetic"),("victim_F","Receiver"),
            ("thermal_rise_K","Heat"))
    for phase,name in (("revision","New answer"),("retained","With initial")):
        samples=[v for v in data if v["phase"]==phase]
        for probe,label in [*probes,(None,"Distinct quantities")]:
            selected=[v for v in samples if probe is None or v["axis"].partition("/")[0]==probe]
            if selected:
                body.append([name,label,len(selected),*decision_counts(selected,"verdict",flags)])
    yield table(["Options","Quantity","Start × probe","Lower","Higher","Reversals",
                 "Intermittent","No separation","Incomplete"],body)
    yield "<p>"+link("data/feedback/starts.csv","All repeat decisions")+"</p>"


DECISIONS={"lower":"↓","higher":"↑","same":"=","overlap":"~","mixed":"±",
           "missing":"?","no pair":"·"}
COMPARATORS={"Astra":"Astra","R13":"R13","human":"strict human",
             "as_saved":"human as saved, mechanical pass"}


def grouped_decisions(source,partial):
    """One vote per declared probe and start. No replacement of missing votes."""
    outputs={}
    registry={b:{axis for _,axis in planned(b)} for b in SMALL|LARGE}
    for row in source:
        if row["phase"]!="both" or row["left"]!="R14":
            continue
        method,board,seed,key=(row[k] for k in ("right","board","seed","axis"))
        code=row["decision"]
        if (board not in registry or key not in registry[board] or method not in COMPARATORS
                or code not in DECISIONS or seed not in {str(s) for s in SEEDS}):
            raise ValueError("unregistered circuit comparison")
        slot=outputs.setdefault((method,board,key),{})
        if seed in slot:
            raise ValueError("repeated circuit comparison")
        slot[seed]=code
    if not partial:
        expected={(m,b,key) for m in COMPARATORS for b,keys in registry.items() for key in keys}
        if set(outputs)!=expected or any(len(slot)!=len(SEEDS) for slot in outputs.values()):
            raise ValueError("missing circuit comparisons")
    return outputs


def vote_string(votes):
    titles=[votes.get(str(s),"pending") for s in SEEDS]
    dots=" ".join(DECISIONS.get(v,"…") for v in titles)
    return ('<span class="votes" title="'+escape(", ".join(titles),quote=True)+'">'+dots+'</span>')


def consistency(source,partial):
    groups=grouped_decisions(source,partial)
    yield '<h2 id="consistency">Did the result repeat on each circuit?</h2>'
    yield """<p>Read each group from left to right, one arrow per start in seed order
    """+", ".join(map(str,SEEDS))+""". ↓ means R14 lower, ↑ higher, = same set,
    ~ overlapping ranges, ± mixed evidence, ? unmatched simulation,
    · no eligible pair and … pending. Each row describes one circuit.
    The same human board is reused on all three starts. Multiple receivers
    or sources would appear on separate lines in probe-name order.</p>"""
    headings=[("dc_W","Loss"),("max_drop_V","Drop"),("concentration_A_mm2","Crowding"),
              ("loop_H","Drive"),("copper_mutual_H","Magnetic"),("shared_ohm","Shared"),
              ("sense_V","Sense"),("victim_F","Victim"),("world_F","Exterior"),
              ("thermal_rise_K","Heat")]
    for arm,title in COMPARATORS.items():
        body=[]
        for board in [*sorted(SMALL),*sorted(LARGE)]:
            selected={key:values for (method,b,key),values in groups.items()
                      if method==arm and b==board}
            if not selected:
                continue
            cells=[]
            for kind,_ in headings:
                cells.append("<br>".join(vote_string(selected[ax]) for ax in sorted(selected)
                                         if ax.partition("/")[0]==kind) or "n/a")
            body.append([escape(board.title()),*cells])
        if body:
            yield "<details"+(" open" if arm in PRIMARY else "")+"><summary>R14 against "+escape(title)+"</summary>"
            yield table(["Circuit",*[label for _,label in headings]],body)
            yield "</details>"
    strict=sorted(b.title() for (m,b,ax),votes in groups.items() if m=="human" and ax=="dc_W"
                  and any(v not in {"no pair","missing"} for v in votes.values()))
    if strict:
        yield "<p>Strict human loss comparisons with matched simulations cover "+escape(", ".join(strict))+".</p>"
    yield "<p>"+link("data/comparison/axes.csv","Probes, interval bounds and evidence by start")+"</p>"


def owner_counts(starts,signals):
    """A context hold still used up an opportunity with two different layouts."""
    states={(r["board"],r["seed"]):r["state"] for r in starts}
    if len(states)!=len(starts):
        raise ValueError("duplicate author start")
    pairs={s for s,status in states.items() if status in ("context hold","held","screen_only")}
    active={s for s in pairs if states[s]!="context hold"}
    by_start={}
    for row in signals:
        key=(row["board"],row["seed"])
        by_start.setdefault(key,set()).add(row["confirmed_choice"])
    if set(by_start)!=active:
        raise ValueError("unmatched author decision")
    return sum({"first","revision"}<=s for s in by_start.values()),len(pairs)


def identified(rows,partial):
    """An actual named layout must beat each of the rival's legal drawings."""
    yield '<h2 id="identified">Could the author identify a better layout?</h2>'
    yield """<p>On the same boards, give client 0.12.7 only R14's own
    passing layouts. Before accessing the independent fields, record a named
    low for each objective separately. Abstain if the short reply cannot
    distinguish them. With only one distinct route there is no choice.
    A win requires a single drawing to beat <b>every</b> eligible rival on
    that quantity. Repeated references to one human layout do not increase
    the number of circuits. This tests the saved readback. No model ran
    again to act on the results.</p>"""
    headings=[("dc_W","Copper loss"),("max_drop_V","Drop"),("concentration_A_mm2","Crowding"),
              ("loop_H","Loop inductance"),("loop_area_mm2","Loop area"),
              ("copper_mutual_H","Magnetic transfer"),("shared_ohm","Shared return"),
              ("sense_V","Sense error"),("victim_F","Receiver"),("world_F","Exterior"),
              ("source_F","Source"),("thermal_rise_K","Board rise")]
    for arm,title in COMPARATORS.items():
        records=[x for x in rows if x["method"]=="R14" and x["opponent"]==arm]
        lookup={r["quantity"]:r for r in records}
        if (len(records)!=len(lookup) or
                (not partial and set(lookup)!={k for k,_ in headings})):
            raise ValueError("incomplete readback objectives")
        body=[]
        for key,label in headings:
            if key not in lookup:
                continue
            d={k:int(v) for k,v in lookup[key].items() if k not in ("method","opponent","quantity")}
            total=sum(d[k] for k in ("identified","better_rival","shared","unresolved","abstained",
                                      "missing","no_pair"))
            if (d["starts"]!=total or not partial and total!=len(SEEDS)*len(SMALL|LARGE)
                    or d["identified"]>d["available"] or d["earliest"]>d["available"]
                    or d["identified"]!=d["single"]+d["readout"]
                    or d["identified"]-d["earliest"]!=d["new"]-d["forgone"]):
                raise ValueError("inconsistent selected layout comparison")
            body.append([label,d["starts"],d["available"],d["earliest"],d["identified"],
                         d["single"],d["readout"],d["better_rival"],d["shared"]+d["unresolved"],
                         d["abstained"],d["missing"],d["no_pair"]])
        if body:
            yield '<details'+(' open' if arm=='Astra' else '')+'><summary>R14 against '+escape(title)+'</summary>'
            yield table(["Measure","Starts","Possible","First","Identified","Only option","From reply",
                         "Better rival","Shared or unclear","Abstained","Missing","No pair"],body)
            yield '</details>'
    yield """<p>Possible counts wins that could be found with the independent
    solver. First uses the earliest eligible R14 route. Identified adds
    only-option wins to actual readback wins. A better rival means at least
    one competitor beats the selected drawing. Missing and no pair take
    precedence over an abstention. Do not sum different objectives.</p>"""
    yield '<p>'+link("data/identified/actions.csv","Selections recorded before scoring")+' · '+link(
        "data/identified/paired.csv","Drawing-level tests")+'</p>'


def own(directory,starts,partial):
    path=directory/"data/owner/directions.csv"
    if not path.is_file() and partial:
        return
    values=rows(path)
    if not {v["method"] for v in starts}<=set(PRIMARY):
        raise ValueError("unrecognized author")
    if not partial and {(v["board"],v["method"],v["seed"]) for v in starts}!={
            (b,m,str(s)) for b in SMALL|LARGE for m in PRIMARY for s in SEEDS}:
        raise ValueError("missing author starts")
    yield "<h2>Can a designer tell which of their own layouts to use?</h2>"
    yield """<p>Re-run client 0.12.7 on just the author's own
    two different eligible layouts, removing all competing methods and
    original layouts. This is a follow-up on the same designs.
    It grants no new revisions or rescued routes. A confirmed choice has
    lower values on every required reference model for this quantity.
    Counts include multiple rails, coupling and loss on the same board.
    A miss means the reference separated the two layouts while the screen
    did not. Misses where the predicted polarity changed are listed
    separately. The client deliberately leaves these for an author to
    check. An unconfirmed choice lacks sufficient reference support.</p>"""
    trials=[]
    checks=[]
    for method in PRIMARY:
        select=[v for v in starts if v["method"]==method]
        signals=[v for v in values if v["method"]==method]
        if not select:
            continue
        trials.append([method,len(select),*decision_counts(select,"state",("no layout","single",
                 "same file","context hold","held","screen_only"))])
        first=sum(r["confirmed_choice"]=="first" for r in signals)
        second=sum(r["confirmed_choice"]=="revision" for r in signals)
        summary=decision_counts(signals,"verdict",("confirmed","opposite","unconfirmed choice",
                                        "missed change","unresolved","held"))
        if summary[0]!=first+second:
            raise ValueError("unattributed first or revised layout")
        both,total=owner_counts(select,signals)
        polarity=sum(r["verdict"]=="missed change" and r["polarity"]=="True" for r in signals)
        checks.append([method,f"{both} / {total}",first,second,*summary[1:3],
                       summary[3]-polarity,polarity,*summary[4:]])
    yield table(["Author","Starts","No layout","Single","Identical","Context hold",
                 "Solver hold","Screened"],trials)
    yield table(["Author","Both useful","First confirmed","Revision confirmed","Opposite",
                 "Unconfirmed choice","Other misses","Sign reversals held","Unresolved","Held"],checks)
    yield """<p>Both useful counts starts where each drawing has at least one
    different confirmed advantage, out of starts with two different
    eligible layouts including those blocked by preflight. All other columns in this table count individual
    quantities. A solver refusal has no confirmed advantage.</p>"""
    yield "<p>"+link("data/owner/directions.csv","Individual decisions")+"</p>"


def brief_checks(directory,data,partial):
    path=directory/"data/handoff/fresh/costs.csv"
    if partial and not path.is_file():
        return
    cost=rows(path)
    yield "<h3>How often is the short advice supported?</h3>"
    yield """<p>A minimum must beat every other eligible drawing on
    comparable measurements. A reported disadvantage compares only with
    the named baseline. A mismatch between displayed quantities and
    reference outputs leaves the claim untested. Holding a whole
    comparison suppresses all its claims. Repeated probes and choices on
    one drawing are dependent.</p>"""
    body=[]
    for kind,name in (("blank","Blank"),("edit","Draft")):
        for records,heading in ((data,"Minimum"),(cost,"Higher cost")):
            samples=[v for v in records if v["kind"]==kind]
            if records is data:
                nums=decision_counts(samples,"result",("confirmed","contradicted","unresolved","missing","unmatched axis"))
            else:
                high,low,mix,over,missing,un=decision_counts(samples,"result",
                    ("higher","lower","mixed","overlap","missing","unmatched axis"))
                nums=[high,low,mix+over,missing,un]
            body.append([name,heading,len(samples),*nums])
    yield table(["Start","Advice","Claims","Supported","Opposed","Unresolved",
                 "Missing","Unmatched"],body)
    yield "<p>"+link("data/handoff/fresh/claims.csv","Minima by drawing")+" · "+link(
          "data/handoff/fresh/costs.csv","Disadvantages by drawing")+"</p>"


def shared_return(directory,data):
    yield '<h2 id="return">How sensitive is a shared return to the solver?</h2>'
    filed=rows(directory/"data/common/drawings.csv")
    counts=decision_counts(filed,"complete",("True","False"))
    if len({v["file"] for v in filed})!=len(filed):
        raise ValueError("repeated four-terminal file")
    yield (f"<p>The independent solver completed {counts[0]} of {len(filed)} "
           "distinct files. The remaining files included unresolved contacts "
           "and memory refusals. The table counts comparisons between drawings.</p>")
    yield """<p>Scan 58309 prompted an independent finite-volume check
    of transfer magnitude between the drive and receiver ports. Swap
    the electrodes and use two registrations with every applicable contact convention.
    Compare to the original PEEC result on the same drawings. Repeated
    files and equivalent editor operations count once within each start.
    The identical-pitch subset overlaps the overall count. Different
    pitches test the combined effects of grids and models. Comparisons
    on one circuit are related.</p>"""
    body=[]
    for label,group in (("Blank","both"),("Draft","edit")):
        for matching in (False,True):
            sub=[v for v in data if v["kind"]==group and (not matching or v["same_grid"]=="True")]
            body.append([label,"Identical" if matching else "All",len(sub),
                         *decision_counts(sub,"status",("agree","opposite","FV only","PEEC only","neither","mixed","missing"))])
    yield table(["Start","Pitches","Pairs","Agree","Opposite","FV only","PEEC only",
                 "Neither","Mixed","Missing"],body)
    clashes={r["case"] for r in data if r["status"]=="opposite"}
    if clashes=={"scan-58309-fit"}:
        yield """<p>Both opposing pairs are edits to one Scan layout.
        PEEC indicates lower shared resistance after editing. Finite
        volumes and the local reviewer indicate higher resistance.
        The difference from the finite-volume study is roughly 0.6 nV
        for 4 mA. Reversing the ports and refining the mesh did not
        settle the sign. Preserve both choices. Missing cases include
        unresolved contacts and resource holds.</p>"""
    yield "<p>"+" · ".join(link("data/common/"+name+".csv",label) for name,label in (
        ("geometry","By geometry"),("cohort","By file pair"),
        ("drawings","Numerical support"),("client","Screen checks")))+"</p>"


def reference_cost(data):
    selected=[r for r in data if r["study"].startswith("both-")]
    if not selected:
        return
    yield "<h2>Independent solver work</h2>"
    yield """<p>Within each combined cohort, count an eligible physical file once,
    including eligible as-saved human references. Count each selected pitch
    once. These are the resource receipts for the matched field probes.
    They exclude routing, finite-volume checks, mesh searches, area heat
    sensitivity and failed or unused grids. Reuse can save execution time.
    Summed worker CPU time is not elapsed campaign time.</p>"""
    body=[]
    for r in sorted(selected,key=lambda x:x["board"]):
        probes=int(r["paired_probes"])
        body.append([r["board"].title(),r["artifacts"],r["paired_artifacts"],probes,
                     f'{float(r["paired_cpu_s"])/60:.1f}' if probes else "—",
                     f'{float(r["paired_peak_KiB"])/1024:,.0f}' if probes else "—"])
    yield table(["Circuit","Eligible saved layouts","Matched layouts","Probe grids","CPU min","Max worker MiB"],body)
    yield """<p>Generated-only supports remain separate from the primary
    matched study. No shared numerical grid means no field comparison here.
    A solved grid does not guarantee that every physical model succeeded.</p>"""


def contributions(data):
    yield '<h2 id="methods">What contributes to completion?</h2>'
    yield """<p>Replay of the same 24 starts with individual steps changed.
    Only the first four rows with Astra use one model call per start.
    The instruction experiment uses fresh responses. The software alternate
    reuses the first response and tries another placement. These follow-up
    results describe mechanisms on reused boards.</p>"""
    labels={"raw":"Astra","capacity":"Astra + R14 fit","instruct":"Instructed Astra",
            "both":"Instructed Astra + R14 fit","autonomous":"Software alone",
            "next":"R14 + second software choice","revise":"R14 + Astra revision"}
    records={(v["method"],v["scope"]):v for v in data}
    if len(records)!=len(data):
        raise ValueError("duplicate summary")
    body=[]
    for key,label in labels.items():
        row=records[key,"all"]
        counts=[records[key,m]["valid"]+" / "+records[key,m]["starts"] for m in ("simple","complex","all")]
        body.append([label,*counts,row["without_restart"],row["upper_timeout"],row["calls"],
                     f'{int(row["tokens"]):,}',f'{float(row["cost_per_start_s"]):.0f} s'])
    yield table(["Procedure","Simple","Complex","Total","Exclude restarts","Timeout ceiling",
                 "Calls","Tokens","Mean per start"],body)
    yield """<p>Exclude restarts treats four interrupted supplemental trials
    as unavailable. The timeout ceiling counts each supplemental native
    timeout as a success even without proof. Those are separate sensitivity
    checks. Time from aborted work is incomplete. No primary result relied
    on such a restart. The same router handled all submissions.</p>"""


def copper_text(data):
    yield "<h2>Did additional edits contribute new choices?</h2>"
    yield """<p>Every row starts at the same original copper as its competitors
    on the same circuit and start. Charge each available slot. Repeated
    proposals are merged by geometry within a family. The software studies
    cover all eligible parents. The model studies use one registered parent
    per circuit. Use the matched parent rows for a head-to-head comparison.</p>"""
    names={"R13":"R13 default and forecast","R14-loss":"R14 default and forecast",
           "R14-quiet-joint":"R14 quiet and joint","author":"Astra and its retry",
           "subsets":"Software subsets of Astra edits","extensions":"Software extensions of Astra edits"}
    for common in (False,True):
        body=[]
        for arm,label in names.items():
            rows=[v for v in data if v["family"]==arm and (not common or v["editor"]=="True")]
            if not rows or not common and arm in ("author","subsets","extensions"):
                continue
            known=[v for v in rows if v["status"]=="complete"]
            values=[sum(int(v[k]) for v in rows) for k in ("scheduled","valid","distinct_changes")]
            body.append([label,len(rows),*values,len(known),
                         *[sum(int(v[k]) for v in known) if known else "—" for k in
                           ("on_front","exclusive_on_front")]])
        if body:
            yield "<h3>"+("Matched author drafts" if common else "All registered drafts")+"</h3>"
            yield table(["Source","Parents","Slots","Valid","Distinct changes",
                         "Graded parents","Nine-axis survivors","Exclusive"],body)
    yield """<p>Frontier counts require a matched grade for every eligible
    geometry on a draft. The original remains in the comparison. A layout
    offered by different families contributes to each source, but counts
    as exclusive to none. No axis weights or priorities are assumed. Missing
    numerical evidence stays outside these counts.</p>"""


def post_edit(directory,partial):
    folder=directory/"data/post-edit"
    if partial and not (folder/"cases.csv").is_file():
        return
    records=rows(folder/"cases.csv")
    offers={"default":"Shared default","readback":"Named loss minimum"}
    keys={r["case"] for r in records}
    if (len(keys)!=27 or len(records)!=2*len(keys) or
            {(r["policy"],r["case"]) for r in records}!={
             (a,k) for a in offers for k in keys}):
        raise ValueError("incomplete draft follow-up")
    yield '<h2 id="routed">Can a copper edit close the gap to a human layout?</h2>'
    yield """<p>This follow-up uses 27 registered drafts across the three
    methods. Test the first operation and the separate minimum identified
    by the local loss report on each existing draft. A named result needs
    supporting local measurements. All selected edits also occur in the
    R13 controls. The two policies overlap. These are further comparisons
    on existing boards and do not affect the blank contest.</p>"""
    body=[]
    sources=set()
    for policy,label in offers.items():
        part=[x for x in records if x["policy"]==policy]
        d=decision_counts(part,"outcome",("recovered","already lower","lost","still higher",
                                         "unresolved","missing","no pair","abstained","no edit"))
        for x in part:
            if x["outcome"]=="recovered":
                if not (x["before"]=="higher" and x["after"]==x["vs_parent"]=="lower"
                        and x["original"]=="as saved only"):
                    raise ValueError("new claim about a human reference")
                sources.add(x["board"])
        changes=Counter(r["vs_parent"] for r in part if r["selected"])
        if set(changes)-{"missing","lower"}:
            raise ValueError("unreported parent comparison")
        body.append([label,changes["lower"],changes["missing"],*d[:2],sum(d[2:5]),*d[5:]])
    yield table(["Policy","Lower vs draft","Missing vs draft","Behind to ahead",
                 "Already ahead","Other paired","Missing vs human","No human pair",
                 "Withheld","No edit"],body)
    names=" and ".join(escape(b.title()) for b in sorted(sources))
    yield (f"<p>The reversals all came from {names}. The original boards "
           "passed as saved but changed on refill. None of these reversals "
           "is a new victory against a stable-refill original. On Lights, "
           "a broader power path reduced current concentration while increasing "
           "capacitive coupling to the receiving net. On Scan, a lower loss "
           "could come with more magnetic pickup.</p>")
    yield "<p>"+" · ".join(link(name,label) for name,label in (
        ("shortlist/routed-lights.png","Lights comparison"),
        ("shortlist/routed-scan.png","Scan comparison"),
        ("data/post-edit/cases.csv","All decisions"),
        ("data/post-edit/axes.csv","Other costs"),
        ("data/edits/repeats.csv","Repeated copper")))+"</p>"


def stopping(data,partial):
    rows_all=[v for v in data if v["scope"]=="all" and v["policy"] in ("native","both")]
    if len(rows_all)!=6:
        raise ValueError("expected native and full replay for every arm")
    yield "<h2>How much does the second route buy?</h2>"
    yield """<p>Retrospective replay. Request a revision after a missing drawing,
    native error or open connection. Otherwise stop at the first clean native
    result. Check all resulting boards independently. The policy cannot see
    the independent grades. Compare with always requesting another attempt.
    Both policies retain the first drawing.</p>"""
    body=[]
    for m in rows_all:
        body.append([m["method"],"Retry failures" if m["policy"]=="native" else "Always retry",
                    m["clean"]+" / "+m["starts"],m["calls"],f'{int(m["gross"]):,}',
                    f'{float(m["mean_s"]):.0f} s',m["missed_unique_survivor"],m["missed_held"]])
    yield table(["Method","Second pass","Valid","Calls","Tokens","Mean per start",
                 "Unique survivors skipped","Ungraded alternatives skipped"],body)
    yield """<p>The last two columns show the opportunity cost of stopping.
    A unique survivor is an additional layout absent from every other arm
    on that start and on the supported nine-axis frontier. Ungraded
    alternatives count additional legal layouts with insufficient evidence
    for this comparison. Some valid first routes still need numerical review.
    A clean native report alone can miss an assembly problem.</p>"""
    if partial:
        yield "<p>Only completed field groups contribute to skipped layout counts.</p>"


SHORT={"raw":"Astra 1","retry":"Astra 2","fit":"R13 1","hybrid":"R13 2",
       "capacity":"R14 1","capacity2":"R14 2","human":"Human"}
PICKS={"dc_W":("Copper",1e6,"µW"),"loop_H":("Loop",1e9,"nH"),
       "concentration_A_mm2":("Concentration",1.,"A/mm²"),
       "copper_mutual_H":("Mutual",1e9,"nH"),"victim_F":("Victim",1e15,"fF"),
       "sense_V":("Sense",1e6,"µV"),"thermal_rise_K":("Rise",1.,"K")}


def leaders(directory,results,partial):
    yield '<h2 id="measurements">Which layouts lead on each measurement?</h2>'
    if (directory/"shortlist/leaders.png").is_file():
        yield image_block("leaders","Individual measurement leaders by circuit and start")
    if (directory/"shortlist/leaders-originals.png").is_file():
        yield "<details><summary>Also include eligible human copper as saved</summary>"
        yield image_block("leaders-originals","Sensitivity to eligible originals with changed fill")
        yield "</details>"
    yield """<p>Each linked layout was lower than every other eligible geometry on
    that start, with disjoint ranges and agreement across the required models.
    Select its name to open the actual board. 1 is the initial attempt and 2
    is the revision. A shared label means identical geometry. The range shows
    the conductor calculation, contact heat model or electrostatic panels.
    No layout wins an axis by default. See the separate Pareto results to
    understand tradeoffs.</p>"""
    expected={(b,str(s)) for b in LARGE|SMALL for s in SEEDS}
    for mode,title in (("strict","Strict eligibility"),("as_saved","Include eligible human originals as saved")):
        groups={}
        for v in results:
            if v["scope"]!=mode:
                continue
            key=v["board"],v["seed"]
            g=groups.setdefault(key,{})
            axis=v["axis"].partition("/")[0]
            if axis in g:
                raise ValueError("specify named probe for multi-port study")
            g[axis]=v
        if set(groups)-expected or not partial and set(groups)!=expected:
            raise ValueError("missing or extra starts")
        body=[]
        for (b,seed),g in groups.items():
            gallery=f"both-{b}/gallery/index.html"
            row=[b.title() if partial and not (directory/gallery).is_file() else link(gallery,b.title()),seed]
            for axis,(label,scale,unit) in PICKS.items():
                x=g[axis]
                if x["status"]!="separated":
                    row.append('<span class="sub">'+escape(x["status"])+'</span>')
                    continue
                h=x["artifact"]
                if not re.fullmatch("[a-f0-9]{64}",h):
                    raise ValueError("invalid drawing ID")
                name=" + ".join(SHORT[k] for k in x["leader"].split())
                href=f"both-{b}/gallery/boards/{h[:24]}.svg"
                bounds=f'{float(x["low"])*scale:.3g}–{float(x["high"])*scale:.3g} {unit}'
                entry=escape(name) if partial and not (directory/href).is_file() else link(href,name)
                row.append(entry+'<br><span class="sub">'+bounds+'</span>')
            body.append(row)
        yield f'<details{" open" if mode=="strict" else ""}><summary>{title}</summary>'
        yield table(["Circuit","Start"]+[x[0] for x in PICKS.values()],body)
        yield "</details>"
    yield """<p>Unresolved means overlapping or conflicting measurements.
    Held means missing numerical evidence. Unopposed means only one eligible
    physical layout. The second view also accepts a clean, mechanically
    feasible published layout whose fill changes on regeneration. Individual
    axis leaders can lack complete evidence for a full-board comparison.</p>"""


def pareto(results):
    yield "<h2>Strict generated layouts on the original nine-axis frontier</h2>"
    yield """<p>Count a shared geometry only once per start. Count exclusive
    contribution only if every strict drawing in the cohort has a complete,
    matched grade and at least two distinct layouts are available.
    The referee excludes human references and electric coupling from this
    ranking. A survivor can reflect a physical tradeoff or uncertainty.</p>"""
    groups={}
    for v in results:
        if v["phase"]=="both":
            groups.setdefault((v["board"],v["seed"]),[]).append(v)
    if not groups:
        raise ValueError("expected both attempts")
    by={}
    owners={a:m for m,p in PRIMARY.items() for a in p}
    for (b,_),group in groups.items():
        valid=[v for v in group if v["strict"]=="True" and v["arm"]!="human"]
        stats=by.setdefault(b,Counter())
        stats["starts"]+=1
        stats["eligible"]+=len({v["artifact_sha"] for v in valid})
        if (len({v["artifact_sha"] for v in valid})<2 or any(v["front"] not in ("survives","dominated") for v in valid)
                or len({v["support_mm"] for v in valid})!=1):
            continue
        stats["comparable"]+=1
        unique={}
        for v in valid:
            found=unique.setdefault(v["artifact_sha"],(v["front"],set()))
            if found[0]!=v["front"]:
                raise ValueError("one artifact has conflicting decisions")
            found[1].add(owners[v["arm"]])
        for result,names in unique.values():
            stats[result]+=1
            if result=="survives":
                stats[next(iter(names)) if len(names)==1 else "shared"]+=1
    body=[]
    for b,s in sorted(by.items()):
        body.append([b.title(),s["eligible"],f'{s["comparable"]} / {s["starts"]}',
                     *[s[k] if s["comparable"] else "—" for k in
                       ("survives","dominated","Astra","R13","R14","shared")]])
    yield table(["Circuit","Eligible","Graded starts","Survive","Dominated",
                 "Astra only","R13 only","R14 only","Shared"],body)


def comparison(directory,rows):
    if not rows:
        return
    yield "<h2>Physical tradeoffs from the two opportunities</h2>"
    yield """<p>For each start, this table compares the best attainable value of
    one quantity at a time across strict results. Different boards can supply
    different minima. In the underlying data each method's low, middle and
    high columns are minimized independently across its available designs.
    The two bounds need not come from one drawing. See the individual
    measurement leaders for actual PCB intervals. Lower is a direction,
    never a combined score. Results
    require common pitches and every qualified member of both methods.
    Each method of measurement must agree on a direction. Mixed readings stay
    separate. An individual reading can be available without a complete
    electrothermal grade. Coupling and loop counts can include multiple
    named probes per start.</p>"""
    axes=[("dc_W","Copper loss"),("max_drop_V","Drop"),
          ("loop_H","Loop inductance"),("concentration_A_mm2","Current concentration"),
          ("copper_mutual_H","Magnetic transfer"),("sense_V","Sense error"),
          ("shared_ohm","Return transfer"),("loop_area_mm2","Loop area"),
          ("victim_F","Clamped victim"),("world_F","Exterior charge"),
          ("thermal_rise_K","Board rise")]
    flags=("lower","higher","same","overlap","mixed","missing","no pair")
    for arm,title in [("Astra","Astra"),("R13","R13"),("human","strict human"),
                      ("as_saved","as-saved human, mechanical pass")]:
        p=[v for v in rows if v["phase"]=="both" and v["left"]=="R14" and v["right"]==arm]
        if not p:
            continue
        body=[]
        for axis,label in axes:
            sample=[r for r in p if r["axis"].partition("/")[0]==axis]
            total=Counter(v["decision"] for v in sample)
            if set(total)-set(flags):
                raise ValueError("unknown verdict")
            if sample:
                body.append([label,*[total[k] for k in flags]])
        yield "<h3>R14 against "+escape(title)+"</h3>"
        yield table(["Quantity","Lower","Higher","Measured identical set","Overlap","Mixed","Missing","No pair"],body)
    yield """<p>Measured identical set means both methods produced the same
    saved artifacts and had matched support. Missing means the required
    evidence could not be matched, even on identical geometries. No pair means at least one method had no qualifying layout.
    As-saved human includes strict human boards and is a separate sensitivity
    analysis. No heat estimate from an auxiliary calculation fills in a
    missing primary result.</p>"""

def hosts(directory,partial):
    base=directory/"data"/"host"
    if not (base/"controls.csv").exists():
        if not partial:
            raise ValueError("missing controls")
        return
    data=rows(base/"controls.csv")
    estimates=rows(base/"trials.csv")
    heat=rows(base/"copper.csv")
    yield '<h2 id="controls">Where the host changes the result</h2>'
    yield """<p>Keep the original components, angles and routes. Add only
    the generated ground zone to the three original layouts that had none.
    Each unchanged control repeats under three seed labels. Count it once.
    The last column is an independent thermal sensitivity range. It combines
    contact assumptions on the same two pitches and cannot clear a primary
    refusal.</p>"""
    body=[]
    for b in ("sockets","register","rails"):
        group="independent-pour-"+b
        rows_b=[v for v in data if v["board"]==b and v["phase"]=="control"
                and v["left"]=="pour" and v["right"]=="human" and v["seed"]==str(SEEDS[0])]
        if not rows_b and partial:
            continue
        options={v["axis"]:v for v in rows_b}
        save=directory/group/"gallery/index.html"
        caption=link(group+"/gallery/index.html",b.title()) if save.is_file() else b.title()
        def compare(metric,scale,unit):
            a=options[metric]
            if (a["decision"] in ("no pair","missing") or
                    not a["left_mid"] or not a["right_mid"]):
                return "unresolved"
            label=f'{float(a["right_mid"])*scale:.4g} → {float(a["left_mid"])*scale:.4g}'
            return label+" "+unit+"<small>"+escape(a["decision"])+"</small>"
        def interval(arm):
            found=[v for v in heat if v["study"]==group and v["seed"]==str(SEEDS[0]) and v["arm"]==arm]
            if len(found)!=1 or not found[0].get("aux_rise_K_low"):
                return "—"
            r=found[0]
            return f'{float(r["aux_rise_K_low"]):.3g}–{float(r["aux_rise_K_high"]):.3g}'
        body.append((caption,compare("dc_W",1e6,"µW"),compare("loop_H/transient",1e9,"nH"),
            compare("sense_V/reference",1e6,"µV"),interval("human")+" → "+interval("pour")+" K"))
    yield table(("Layout","Copper loss","Loop","Sense","Auxiliary rise"),body)
    yield """<p>Each arrow runs from the published drawing to that same
    drawing with the host ground zone. Displayed electrical values are
    field medians. The direction label also requires agreement of all
    specified methods for that axis. Unresolved measurements cannot
    contribute a win.</p>"""
    pose=[r for r in estimates if r["arm"]=="host"]
    if pose:
        passed=sum(r["strict"]=="True" for r in pose)
        yield f"""<p>In a separate test the common router started with the
        human placement and the same blank as the machine trials. It
        returned a strictly eligible layout on <b>{passed}/{len(pose)}</b>
        scheduled starts in the available groups. The comparison below
        uses one first placement on each side. The reference here is the
        host's new route on the original poses.</p>"""
        def counts(a,axis):
            q=Counter(r["decision"] for r in data if r["phase"]=="first"
                       and r["left"]==a and r["right"]=="host" and r["axis"]==axis)
            if sum(q.values())!=len(pose):
                raise ValueError("incomplete matched controls")
            return f'{q["lower"]} / {q["higher"]} / {sum(q.values())-q["lower"]-q["higher"]}'
        ordered=("dc_W","loop_H/transient","copper_mutual_H/transient","sense_V/reference","thermal_rise_K")
        if len({(r["board"],r["seed"]) for r in data if r["phase"]=="first" and r["right"]=="host"})==len(pose):
            yield table(("Placement","Loss","Loop","Mutual","Sense","Board rise"),
                        [[m]+[counts(m,k) for k in ordered] for m in PRIMARY])
            yield """<p>Counts show lower / higher / other. The last group includes
            overlaps, disagreements, missing grids and ineligible starts.
            See the controls file for separate categories.</p>"""
        galleries=sorted(directory.glob("independent-host-*/gallery/index.html"))
        yield "<p>"+" · ".join(link(p.relative_to(directory).as_posix(),p.parents[1].name.split("-")[-1].title())
                                for p in galleries)+"</p>"


def heated_menus(directory,partial):
    """Adding a thermal input to an author's own two alternative layouts."""
    base=directory/"data/thermal/author"
    if partial and not (base/"pairs.csv").is_file():
        return
    book=rows(base/"pairs.csv")
    authors=rows(directory/"data/owner/starts.csv")
    enrolled={(a["method"],a["board"],a["seed"]) for a in authors if a["eligible"]=="2"}
    keys={(a["method"],a["board"],a["seed"]) for a in book}
    if keys!=enrolled or len(keys)!=len(book):
        raise ValueError("thermal replay changed author cohort")
    if any(x["identical_shared_readings"]!="True" or
           int(x["other_changes"]) and x["state"]!="held" for x in book):
        raise ValueError("nonthermal data changed")
    yield '<h2 id="heating">What if the model supplies component heat?</h2>'
    yield """<p>The 0.12.7 reviewer receives heat flow into the PCB, cooling
    and two assumptions about how the contacts share that heat. This is
    a separate replay of the author's original two eligible drawings.
    The initial electrical comparisons had no thermal input. Keep the
    original and thermal holds separate. The alternate reference tests
    a different treatment of partially filled substrate cells. Never add
    confirmations across the two references.</p>"""
    body=[]
    columns=("confirmed","opposite","unconfirmed choice","missed change","unresolved","held")
    for method in PRIMARY:
        group=[x for x in book if x["method"]==method]
        for key,name in (("primary_check","Primary"),("aux_check","Alternate")):
            if any(x[key] not in columns for x in group):
                raise ValueError("unrecognized thermal decision")
            body.append([method,name,len(group),*decision_counts(group,key,columns)])
    yield table(["Author","Reference","Pairs","Confirmed","Opposite","Unconfirmed",
                 "Missed","Unresolved","Held"],body)
    extra=Counter(x["board"] for x in book if x["state"]=="held" and x["prior_status"]!="held")
    if extra:
        names=", ".join(f"{b.title()} ({n})" for b,n in sorted(extra.items()))
        yield (f"<p>Adding heat placed further comparisons on hold for {escape(names)}. "
               "The earlier electrical readings are unchanged. Do not infer a thermal "
               "preference from loss alone. Board rise excludes internal junction "
               "resistance and is not a component temperature.</p>")
    yield "<p>"+link("data/thermal/author/measurements.csv","Predicted rise ranges")+' · '+link(
        "data/thermal/author/pairs.csv","Directions and costs")+' · '+link(
        "data/thermal/author/selection.csv","Temperature choices")+"</p>"


def release_heat(directory,partial):
    base=directory/"data/thermal/updated"
    if partial and not all((base/f).is_file() for f in ("changes.csv","controls.csv","pairs.csv")):
        return
    changes=rows(base/"changes.csv")
    pairs=rows(base/"pairs.csv")
    controls=rows(base/"controls.csv")
    old=rows(directory/"data/thermal/author/pairs.csv")
    now={row["case"]:row for row in changes}
    if len(changes)!=len(now) or len(pairs)!=len(now) or len(old)!=len(now):
        raise ValueError("missing thermal replay")
    for field,group in (("old",old),("new",pairs)):
        ids={"-".join(x[k] for k in ("board","seed","method")):x["state"] for x in group}
        if ids!={k:q[field] for k,q in now.items()}:
            raise ValueError("different heating cohorts")
    if not all(r["all_old_values_unchanged"]=="True" and
               (r["old"]=="held" or r["new"]==r["old"]) for r in changes):
        raise ValueError("thermal regression")
    by_grid={}
    for r in controls:
        by_grid.setdefault((r["pcb"],r["mesh"]),set()).add(r["heat_input"])
    if (len({k[0] for k in by_grid})!=6 or len(controls)!=34 or
            any(len(v)!=2 for v in by_grid.values()) or len(by_grid)*2!=len(controls)):
        raise ValueError("incomplete direct control")
    cleared=sum(r["new"]=="screen_only" for r in changes)
    gain=sum(r["new"]!=r["old"] for r in changes)
    yield "<h3>Rechecking the same inputs with 0.12.8</h3>"
    yield (f"<p>The packaged reviewer now returned {cleared} of {len(now)} "
           f"thermal comparisons, recovering {gain} after a bounded mesh "
           "retry and a check against the original equations. All previous "
           "measurements were unchanged. Recovered readings without a matching "
           "primary reference remain unconfirmed.</p>")
    columns=("confirmed","opposite","unconfirmed choice","missed change","unresolved","held")
    yield table(["Reference","Confirmed","Opposite","Unconfirmed","Missed","Unresolved","Held"],
                [[label,*decision_counts(pairs,key,columns)]
                 for key,label in (("primary_check","Primary"),("aux_check","Alternate"))])
    peak=max(abs(float(r["peak_diff_K"])) for r in controls)
    pad=max(abs(float(r["max_contact_diff_K"])) for r in controls)
    yield (f"<p>Direct factorization on six Register drawings checked {len(by_grid)} meshes "
           f"and two heat distributions per mesh. Maximum discrepancies were {peak:.3g} K "
           f"at peak and {pad:.3g} K at contacts. This checks the discrete equations. "
           "Uncertainty in the physical model and cooling conditions remains.</p>")
    yield "<p>"+" · ".join(link("data/thermal/updated/"+name+".csv",label) for name,label in (
        ("pairs","Revised directions"),("measurements","Temperatures"),("changes","Changes"),
        ("controls","Direct comparisons")))+"</p>"


def additional_humans(directory,partial):
    """Count actual layouts once. No envelope, alias or primary grade."""
    folder=directory/"data/human"
    if partial and not all((folder/k).is_file() for k in ("slots.csv","decisions.csv")):
        return
    ledger=rows(folder/"slots.csv")
    registered={}
    for s in ledger:
        if s["strict"]!="True":
            continue
        key=s["board"],s["seed"],s["arm"]
        if key in registered:
            raise ValueError("duplicate human comparison slot")
        registered[key]=s["file_sha"]
    axes=("dc_W","thermal_rise_K","loop_H","copper_mutual_H","shared_ohm","victim_F")
    by_file={}
    seen=set()
    for d in rows(folder/"decisions.csv"):
        key=d["board"],d["seed"],d["arm"]
        axis=d["axis"].split("/")[0]
        if key not in registered or axis not in axes:
            continue
        if d["file_sha"]!=registered[key] or (key,axis) in seen:
            raise ValueError("unmatched or duplicate physical comparison")
        seen.add((key,axis))
        k=d["board"],registered[key],axis
        vote=d["decision"],d["support"],d["human_sha"],d["axis"]
        if by_file.setdefault(k,vote)!=vote:
            raise ValueError("different results on identical human comparison")
    if seen!={(key,a) for key in registered for a in axes}:
        raise ValueError("missing supplemental measurements")
    yield '<h2 id="human">Additional comparisons with the original human copper</h2>'
    yield """<p>Separate sensitivity checks on two original boards with
    incomplete primary comparisons. Keep every independently qualified
    generated layout from the three methods once per drawing. Each entry
    counts <b>lower / higher / other</b> against the same original.
    Other includes missing data. Both human boards began without a ground
    pour. Common host defaults can account for some of the change.</p>"""
    body=[]
    for b,pic in (("rails","alternative-rails"),("register","low-register")):
        unique={v for key,v in registered.items() if key[0]==b}
        title=link(f"shortlist/{pic}.png",b.title()) if (
            directory/f"shortlist/{pic}.png").is_file() else b.title()
        line=[title,len(unique)]
        for a in axes:
            totals=Counter(by_file[b,x,a][0] for x in unique)
            line.append(f'{totals["lower"]} / {totals["higher"]} / '
                        f'{len(unique)-totals["lower"]-totals["higher"]}')
        body.append(line)
    yield table(["Board","Distinct","Loss","Rise","Drive L","Magnetic",
                 "Shared return","Receiver charge"],body)
    yield """<p>Three Register layouts have only finite-volume checks on
    loss, drop and sensing. The others have paired evidence. On Rails,
    the finer solver held and the available two pitches are close together.
    The human shared-return value is near zero. These checks do not
    override the original holds or establish general convergence.</p>"""
    yield "<p>"+link("data/human/decisions.csv","Directions and support")+' · '+link(
        "data/human/slots.csv","All attempts")+' · '+link(
        "data/human/sweeps.csv","Grid checks")+"</p>"


def details(directory):
    figures=directory/"shortlist"
    if figures.is_dir():
        good=sorted(p for p in figures.glob("*.png") if p.stem not in {"leaders","leaders-originals","budget"})
        if good:
            yield '<h2 id="pictures">Selected tradeoffs</h2>'
            for p in good:
                href=escape(p.relative_to(directory).as_posix(),quote=True)
                yield (f'<a class="figure" href="{href}"><img alt="{escape(p.stem)}" '
                       f'loading="lazy" src="{href}"></a>')
    galleries=sorted(directory.glob("edit-*/gallery/index.html"))
    if galleries:
        yield """<h2>Edits from a common routed draft</h2>
        <p>These trials start from a verified board. An edit cannot rescue
        a blank-layout failure. Count each arm and unchanged result separately.
        The direct author's output, a feasible subset and a software
        extension are distinct interventions. The finalist with the lowest
        loss can also have the highest coupling.</p>"""
        for b,group in groupby(galleries,key=lambda p:p.parents[1].name.split("-")[1]):
            yield "<p><b>"+escape(b.title())+"</b> &nbsp; "+" · ".join(
                link(p.relative_to(directory).as_posix(),p.parents[1].name.split("-",2)[2])
                for p in group)+"</p>"
    others=sorted(directory.glob("independent-feedback-*/gallery/index.html"))
    if others:
        yield "<h2>Feedback repeats</h2>"
        yield "<p>"+" · ".join(link(p.relative_to(directory).as_posix(),p.parents[1].name.split("-")[-1].title())
                                      for p in others)+"</p>"
    yield from assumptions()
    yield """<h2>How to use the measurements</h2>
    <p>Drive-loop inductance and area indicate sensitivity to a changing
    current. Mutual transfer, sense voltage and clamped charge measure
    different ways an aggressor can reach another circuit. Exterior charge
    is an electric field proxy. These are prescribed probes. They do not
    predict radiated emissions, leakage through insulation, junction
    temperatures or closed-loop behavior. Use the actual loads and operating
    environment for any decision.</p>
    <p>Reference comparisons use independent current, electromagnetic and
    thermal calculations. The two-grid ranges describe numerical variation.
    They do not cover every modeling error. A missing value is unknown.
    A measured survivor may have unresolved tradeoffs on some axes. Where
    no common support was achieved, use the case as a routing result only.</p>"""
    files=sorted((directory/"data").rglob("*"))
    if files:
        yield '<h2 id="evidence">Downloadable evidence</h2><ul>'
        for f in files:
            if f.is_file():
                yield "<li>"+link(f.relative_to(directory).as_posix(),
                                   f.relative_to(directory/"data").as_posix())+"</li>"
        yield "</ul>"


def check(directory):
    count=0
    files=set()
    todo=[directory.resolve()]
    while todo:
        with os.scandir(todo.pop()) as entries:
            for entry in entries:
                if entry.is_symlink():
                    raise ValueError("unexpected link inside report")
                if entry.is_dir(follow_symlinks=False):
                    todo.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    files.add(Path(entry.path))
    for f in sorted(files):
        if f.suffix!=".html":
            continue
        data=f.read_text(encoding="utf8")
        for url in re.findall(r"""(?:src|href)=['"]([^'"]+)['"]""",data):
            page,_,anchor=url.partition("#")
            target=Path(os.path.normpath(f.parent/unquote(page))) if page else f
            if target not in files:
                raise ValueError("unresolved link from "+f.name+" to "+url)
            if anchor:
                html=data if not page else target.read_text(encoding="utf-8")
                if not re.search(r"""\bid\s*=\s*['"]"""+re.escape(unquote(anchor))+r"""['"]""",html):
                    raise ValueError("unresolved fragment "+url)
            count+=1
    return count


CSS="""body{font:17px/1.52 system-ui,sans-serif;color:#16343c;background:#f5f8f8;margin:0 auto;
max-width:1150px;padding:clamp(15px,4vw,54px)}h1,h2,h3{line-height:1.16}
h1{font-size:clamp(32px,6vw,58px);max-width:20em;margin:0 0 .7em}
h2{margin-top:2em}p{max-width:82ch}a{color:#006663;text-underline-offset:.19em}
b{font-weight:680}table{width:100%;border-collapse:collapse;background:white;
font-size:.91rem;font-variant-numeric:tabular-nums}
td,th{text-align:right;border-bottom:1px solid #dce5e5;padding:10px;white-space:nowrap}
th{color:#f5f9f9;background:#193740}td:first-child,th:first-child{text-align:left}
.votes{font:600 .93rem ui-monospace,monospace;letter-spacing:-.8px}.wide{overflow-x:auto;margin:1.4em 0}
img{width:100%;height:auto;display:block;margin:1em 0}
.figure:hover img{outline:2px solid #118670}
.takeaway{padding:1em 1.25em;background:#e5f3ed;border-left:.3em solid #117766}
.choices{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(min(225px,100%),1fr))}
.choices a{display:block;background:white;padding:12px;text-decoration:none;line-height:1.35}
.choices img{margin:0 0 12px}.choices a:hover,.choices a:focus{outline:2px solid #117766}
.choices small{font-size:.82rem;letter-spacing:.03em;margin:.5rem 0}
.choices b{text-decoration:underline}.choices span{display:block;color:#24414b;margin-top:.4rem;font-size:.92rem}
details{padding:.5em 0}summary{cursor:pointer;font-weight:650;color:#164b51}
.sub{font-size:.88em;color:#405364}tr:hover td{background:#f2faf8}
small{display:block;color:#116660;font-size:.95em;margin:0 0 1em}"""


def build(directory,partial):
    data=directory/"data"
    gates=rows(data/"primary-gates.csv")
    cost=rows(data/"arm-cost.csv")
    axes=data/"comparison/axes.csv"
    if not partial:
        for b in SMALL|LARGE:
            if not (directory/f"both-{b}/gallery/index.html").is_file():
                raise ValueError("missing board comparison")
        if not axes.is_file():
            raise ValueError("missing results")
    h="Field verification in progress" if partial else "Paired layout study"
    content=['<!doctype html><html lang="en"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>HaslamPCB · R14</title>',f'<style>{CSS}</style><body>',
             f'<small>HaslamPCB   /   R14   ·   {h}</small>',
             '<h1>Layout assistance on eight unseen circuits</h1>']
    content.extend(introduction(directory))
    content.extend(findings(directory,gates,partial))
    content.append('<h2 id="boards">Completed layouts and design costs</h2>')
    content.extend(overview(directory,gates,cost))
    content.append("""<p><b>Why the human comparison needs care.</b> The blank
    setup supplies ground copper to all three methods. Sockets, Register
    and Rails originally had no poured zone. Clip and Chime also use
    different plane configurations in the original and the blank.
    A lower loss than a published layout can reflect a host default.
    No automatic plane gain is credited to the placement advice.</p>""")
    if (directory/"shortlist/budget.png").is_file():
        content.append(image_block("budget","First valid layout at each time and token budget"))
    tests=(("policy/costs.csv",lambda r:stopping(r,partial)),
           ("ablation/ablation.csv",contributions),
           ("edits/marginal.csv",copper_text),
           ("feedback/starts.csv",duplicated_feedback),
           ("leaders.csv",lambda r:leaders(directory,r,partial)),
           ("comparison/trials.csv",pareto),
           ("pareto/menus.csv",sensitivity),
           ("pareto/client.csv",preservation),
           ("comparison/axes.csv",lambda r:consistency(r,partial)),
           ("comparison/axes.csv",lambda r:comparison(directory,r)),
           ("joint/counts.csv",joint),
           ("client/accuracy.csv",review_accuracy),
           ("client/costs.csv",run_cost),
           ("handoff/fresh/menus.csv",reading),
           ("handoff/fresh/claims.csv",lambda r:brief_checks(directory,r,partial)),
           ("owner/starts.csv",lambda r:own(directory,r,partial)),
           ("identified/summary.csv",lambda r:identified(r,partial)),
           ("common/geometry.csv",lambda r:shared_return(directory,r)),
           ("field/groups.csv",reference_cost))
    for filename,present in tests:
        f=data/filename
        if f.is_file():
            content.extend(present(rows(f)))
        elif not partial:
            raise ValueError("missing report data "+filename)
    content.extend(post_edit(directory,partial))
    content.extend(heated_menus(directory,partial))
    content.extend(release_heat(directory,partial))
    content.extend(hosts(directory,partial))
    content.extend(additional_humans(directory,partial))
    content.extend(details(directory))
    content.append("</body></html>")
    page=directory/"index.html"
    page.write_text("\n".join(content),encoding="utf8")
    print("Verified",check(directory),"local links")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--partial",action="store_true")
    build(**vars(p.parse_args()))
