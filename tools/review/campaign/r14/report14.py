# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a local, script-free portfolio index with comparison data and drawing links."""
from argparse import ArgumentParser
from collections import Counter
import csv
from html import escape
from itertools import groupby
from pathlib import Path
import os
import re
from urllib.parse import unquote

from compare14 import LARGE, PRIMARY, SMALL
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


def comparison(directory,rows):
    if not rows:
        return
    yield "<h2>Physical tradeoffs from the two opportunities</h2>"
    yield """<p>For each start, this table compares the best attainable value of
    one quantity at a time across strict results. Different boards can supply
    different minima. Lower is a direction, never a combined score. Results
    require common pitches and every qualified member of both methods.
    Each method of measurement must agree on a direction. Mixed readings stay
    separate. An individual reading can be available without a complete
    electrothermal grade. Coupling and loop counts can include multiple
    named probes per start.</p>"""
    axes=[("dc_W","Copper loss"),("max_drop_V","Drop"),
          ("loop_H","Loop inductance"),("concentration_A_mm2","Current concentration"),
          ("copper_mutual_H","Magnetic transfer"),("sense_V","Sense error"),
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
        yield table(["Quantity","Lower","Higher","Identical set","Overlap","Mixed","Missing","No pair"],body)
    yield """<p>Identical set means both methods produced the same saved
    artifacts. Missing means the required numerical evidence could not be
    matched. No pair means at least one method had no qualifying layout.
    As-saved human includes strict human boards and is a separate sensitivity
    analysis. No heat estimate from an auxiliary calculation fills in a
    missing primary result.</p>"""

def details(directory):
    figures=directory/"shortlist"
    if figures.is_dir():
        good=sorted(figures.glob("*.png"))
        if good:
            yield "<h2>Selected tradeoffs</h2>"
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
        yield "<h2>Downloadable evidence</h2><ul>"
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
.wide{overflow-x:auto;margin:1.4em 0}
img{width:100%;height:auto;display:block;margin:1em 0}
.figure:hover img{outline:2px solid #118670}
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
    content.extend(overview(directory,gates,cost))
    if axes.is_file():
        content.extend(comparison(directory,rows(axes)))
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
