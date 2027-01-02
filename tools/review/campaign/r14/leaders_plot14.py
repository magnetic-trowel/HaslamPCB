# SPDX-License-Identifier: GPL-3.0-or-later
"""Show all individual direction leaders, including unresolved starts."""
from argparse import ArgumentParser
from pathlib import Path

from compare14 import SMALL,LARGE,SEEDS
from leaders14 import AXES
from policy14 import rows
from showcase14 import label,paint


COLS={"dc_W":"Loss","max_drop_V":"Drop","concentration_A_mm2":"Crowding",
      "loop_H":"Loop L","loop_area_mm2":"Loop area",
      "copper_mutual_H":"Mutual","shared_ohm":"Shared R","sense_V":"Sense",
      "victim_F":"Victim C","world_F":"Exterior C","thermal_rise_K":"Board ΔT"}
METHODS={"R14":("#047965","white"),"R13":("#6752ac","white"),"Astra":("#a95213","white"),
         "human":("#245779","white"),"shared":("#c7d9d9","#17394d")}
MISSING={"unresolved":"Overlap","unopposed":"Solo","held":"Held","no layout":"None"}
BOARDS=("sockets","lights","scan","gain","register","rails","clip","chime")


def groups(data,scope,partial):
    if set(COLS)!=AXES or set(BOARDS)!=(SMALL|LARGE):
        raise ValueError("update axes or panel")
    selected={}
    for v in data:
        if v["scope"]!=scope:
            continue
        key=v["board"],int(v["seed"])
        axis=v["axis"].partition("/")[0]
        if axis in selected.get(key,{}) or axis not in COLS:
            raise ValueError("duplicate or unknown named probe")
        selected.setdefault(key,{})[axis]=v
    expected={(b,s) for b in BOARDS for s in SEEDS}
    if not selected or set(selected)-expected or not partial and set(selected)!=expected:
        raise ValueError("incomplete campaign")
    for b in BOARDS:
        if not any((b,s) in selected for s in SEEDS):
            continue
        for s in SEEDS:
            line=selected[b,s]
            if set(line)!=set(COLS):
                raise ValueError("missing individual support decision")
            yield b,s,line


def show(data,scope,partial):
    ordered=list(groups(data,scope,partial))
    x0,w=304,137
    width=x0+len(COLS)*w+36
    end=196+len(ordered)*40+len(ordered)//3*13
    height=end+183
    title="Strict native eligibility" if scope=="strict" else "Includes eligible human originals as saved"
    if partial:
        title="Completed groups only   /   "+title
    h=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
       f'<rect width="{width}" height="{height}" fill="#f1f5f5"/>',
       label(36,55,"Which layout leads on each measurement?",34,bold=True),
       label(width-36,55,title,21,right=True),
       label(36,97,"Each cell compares every eligible layout on one circuit and start. A leader must separate across both grids and all required models.",22),
       label(36,157,"Circuit",21,bold=True),label(x0-26,157,"Start",21,bold=True,right=True)]
    def mid(x,y,v,color="#17394d",size=20,strong=True):
        return label(x,y,v,size,color,bold=strong).replace('anchor="start"','anchor="middle"')
    for i,c in enumerate(COLS.values()):
        h.append(mid(x0+(i+.5)*w,157,c))
    for j,(b,s,line) in enumerate(ordered):
        y=178+j*40+j//3*13
        if j%3==0:
            h.append(label(36,y+66,b.title(),23,bold=True))
        h.append(label(x0-26,y+26,str(s),20,"#435e63",right=True))
        for i,k in enumerate(COLS):
            v=line[k]
            if v["status"]=="separated":
                owner=v["unique_method"]
                bg,fg=METHODS[owner]
                txt={"human":"Human","shared":"Shared"}.get(owner,owner)
            else:
                txt=MISSING[v["status"]]
                bg,fg=("#dce5e7","#415866") if txt=="Overlap" else ("#fafcfc","#6b7b84")
            x=x0+i*w
            h.extend([f'<rect x="{x+1}" y="{y}" rx="4" width="{w-3}" height="37" fill="{bg}"/>',
                      mid(x+w/2,y+26,txt,fg,19,v["status"]=="separated")])
    note=("Human boards must also reproduce their fill. Held cells include cases with one or more unavailable physical models." if scope=="strict" else
          "Original human copper may have a changed fill here. Eligibility still requires mechanical checks and a clean submitted native board.")
    h.extend([label(36,end+24,"Shared means identical winning copper. Overlap includes mixed directions. Solo means a single eligible layout. Held means insufficient evidence.",20),
              label(36,end+61,"Crowding uses loss-weighted RMS current density. Loop L is the drive inductance. Mutual and shared R are transfer magnitudes. Sense is a DC voltage.",20),
              label(36,end+98,"Victim and exterior capacitance are coupling proxies. Board ΔT is predicted steady rise. The measurements cannot be added into a winner count.",20),
              label(36,end+135,note,20)," </svg>"])
    return "".join(h)


def main(leaders,out,partial):
    data=rows(leaders)
    for scope,file in (("strict","leaders"),("as_saved","leaders-originals")):
        paint(show(data,scope,partial),out/file)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("leaders",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
