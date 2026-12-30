# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a read-only gallery bundle. Paths are relative to the bundle root."""
import argparse,hashlib,html,json,os,re,shutil
from pathlib import Path
from html.parser import HTMLParser

class Links(HTMLParser):
    def __init__(self):super().__init__();self.refs=[]
    def handle_starttag(self,name,attrs):
        for key,value in attrs:
            if key in ("src","href","poster")and value:self.refs.append(value)
def scan(path, root):
    if path.is_symlink():raise ValueError("unexpected symlink")
    if path.suffix==".png":return
    if path.suffix not in [".html",".csv",".json",".svg",".txt"]:raise ValueError(path.suffix)
    s=path.read_text(encoding="utf-8")
    if re.search(r"(?i)(?:[\\/](?:home|mnt|users)[\\/]|(?<![a-z])[a-z]:[\\/]|mailto:|\bgithub\.com|[\w.-]+@[\w.-]+\.[a-z]{2,}|<script\b|\.kicad_(?:pcb|pro)|\b"+re.escape(Path.home().name)+r"\b)",s):
        raise ValueError(f"unsanitized output {path.name}")
    if path.suffix in (".html",".svg"):
        z=Links();z.feed(s)
        for link in z.refs:
            q=link.split("#")[0]
            if not q:continue
            dest=(path.parent/q).resolve()
            if q.startswith("/")or ":"in q or not dest.is_file()or root.resolve()not in dest.parents:
                raise ValueError(f"nonlocal link in {path.name}")

def title(n):
    if n=="drawings":return "Direct placement and routing"
    if n=="routed":return "Placement with the shared router"
    if re.fullmatch("(?:edit|fin)[a-f]",n):
        return ("Copper edits" if n.startswith("edit") else "Heat-spreading supplements")+" · "+n[-1].upper()
    raise ValueError("unexpected cohort")
def effects_table(document):
    groups=[]
    for group in document["totals"]:
        cells=[]
        for key in ("original_both/dc_W","contact_both/dc_W","contact_both/max_drop_V","area","split"):
            counts=group["directions"][key]
            assert sum(counts.values())==group["count"]
            unresolved=sum(counts[k]for k in ("equal","overlap","reversal"))
            cells.append("<td>"+" / ".join(map(str,(counts["lower"],counts["higher"],unresolved,
                                                   counts["same"],counts["missing"],counts["held"])))+"</td>")
        groups.append("<tr><th>"+html.escape(group["arm"]+" vs "+group["baseline"])+"</th><td>"+
                      str(group["count"])+"</td>"+"".join(cells)+"</tr>")
    return """<h2>Supplemental edit comparisons</h2>
<p>Each cell counts lower, higher, unresolved or equal, identical, missing, then held.
Lower is favorable. DC and drop require both independent finite-volume and field evidence.
Thermal directions span both contact distributions at two shared pitches.
Unchanged choices and incomplete evidence remain in the denominator.</p>
<div style="overflow-x:auto"><table><thead><tr><th>Selection</th><th>Pairs</th>
<th>DC · original</th><th>DC · contact check</th><th>Drop · contact check</th>
<th>Rise · area</th><th>Rise · split</th></tr></thead><tbody>"""+"".join(groups)+"""
</tbody></table></div><p><a href="effects.json">All diagnostic counts and per-case outcomes</a></p>"""
def write(index,batches,pictures):
    def tags(n):
        area="<a href='"+n+"/balance.json'>Area-conservative thermal check</a>" if(index.parent/n/"balance.json").exists() else ""
        split="<a href='"+n+"/split.json'>Split-cell diagnostic</a>" if(index.parent/n/"split.json").exists() else ""
        return "<section><a href='"+n+"/index.html'>"+html.escape(title(n))+" →</a>"+area+split+"</section>"
    summary=index.parent/"effects.json"
    table=effects_table(json.loads(summary.read_text())) if summary.is_file() else ""
    index.write_text("""<!doctype html><html lang=en><head><meta charset=utf-8><title>R12 layout comparison</title>
<meta name=viewport content="width=device-width, initial-scale=1"><style>
body{font:17px/1.54 system-ui;background:#f2f7f4;color:#152e36;margin:4% auto;max-width:1060px;padding:1.4rem}
a{color:#056a67;font-weight:650;text-decoration:none}a:hover{text-decoration:underline}h1{font-size:2.25rem;letter-spacing:-.045em}
section{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.45rem;padding:1rem;border-bottom:1px solid #c3d3ce;background:white}
small{color:#415864;font-weight:700;letter-spacing:.22em}img{width:100%;display:block;margin:1rem auto}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:.84rem}
td,th{padding:.5rem;text-align:left;border-bottom:1px solid #c3d3ce;white-space:nowrap}
</style></head><body><small>HASLAMPCB / R12</small><h1>Independent board review</h1>
<p>Open a study to see saved copper, submitted choices, native checks and matched ranges.
Incomplete and mechanically held submissions are included for diagnosis. These simulations are not hardware approval.
The gallery covers submitted designs. Unsubmitted trials require the separate attempt ledger.</p>
<p>The supplemental thermal checks use the actual board area in each cell. A separate diagnostic resolves disconnected passive
fragments only when the cell contains no copper, heat source or via. Neither changes original coverage or scores.
Compare paired directions only on the same operating conditions and common grid support. Duplicated artifacts are not independent trials.</p>
"""+table+"\n".join(tags(n)for n in batches)+
"\n".join("<a href='"+n+".png'><img alt='"+html.escape(n)+"' src='"+n+".png'></a>"for n in pictures)+"</body></html>", encoding="utf-8")
def publish(root, bundles, destination):
    destination.mkdir(exist_ok=True,parents=True)
    for name in bundles:
        title(name)
        cohort=root/name
        src=cohort/"gallery"
        assert (src/"index.html").exists()
        dest=destination/name
        for f in sorted(src.rglob("*")):
            if not f.is_file():continue
            scan(f,src)
            out=dest/f.relative_to(src)
            out.parent.mkdir(exist_ok=True,parents=True)
            if not out.exists()or out.read_bytes()!=f.read_bytes():
                shutil.copyfile(f,out)
            assert f.read_bytes()==out.read_bytes()
        extra=root.parent/"area12"/(name+"-balance.json")
        if extra.exists():
            scan(extra,root.parent/"area12")
            shutil.copyfile(extra,dest/"balance.json")
        diagnostic=root.parent/"split12"/(name+"-balance.json")
        if diagnostic.exists():
            scan(diagnostic,root.parent/"split12")
            assert json.loads(diagnostic.read_text())["preceding_summary"]==hashlib.sha256(extra.read_bytes()).hexdigest()
            shutil.copyfile(diagnostic,dest/"split.json")
    effects=root.parent/"effects12.json"
    if effects.is_file() and all((destination/("edit"+k)/"index.html").is_file()for k in "abcdef"):
        scan(effects,root.parent)
        shutil.copyfile(effects,destination/"effects.json")
    for sheet in sorted((root.parent/"sheets").glob("*.png")):
        assert re.fullmatch("[a-zA-Z0-9_-]+",sheet.stem)
        shutil.copyfile(sheet,destination/sheet.name)
    batches=sorted(p.parent.name for p in destination.glob("*/index.html"))
    sheets=sorted(p.stem for p in destination.glob("*.png"))
    write(destination/"index.html",batches,sheets)
    lines=[]
    for file in sorted(destination.rglob("*")):
        if not file.is_file()or file.name=="SHA256.txt":continue
        scan(file,destination)
        lines.append(hashlib.sha256(file.read_bytes()).hexdigest()+"  "+file.relative_to(destination).as_posix())
    (destination/"SHA256.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("galleries",len(batches),"sheets",len(sheets),"files",len(lines))
if __name__ == "__main__":
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('dest',type=Path);a.add_argument('batches',nargs='+')
    args=a.parse_args();publish(args.root,args.batches,args.dest)
