# SPDX-License-Identifier: GPL-3.0-or-later
"""Schedule checks across a saved portfolio. Never certify a design from a screen."""
from math import isfinite

from .alternatives_brief import _span, _risk
from .summary import digest


def shift(reports,key,old,new):
    """Direction of both interval ends on every available matching pass."""
    votes=set()
    for doc in reports:
        if doc.get("holds") or key not in doc["measurements"]:
            return None
        by=dict(zip(doc["order"],doc["measurements"][key],strict=True))
        if by.get(old) is None or by.get(new) is None:
            return None
        signs=doc.get("signed",{}).get(key,{})
        if key.startswith("copper_partial_"):
            bands=[]
            for name in (old,new):
                raw=signs.get(name)
                band=raw if isinstance(raw,list) else [raw,raw]
                if len(band)!=2 or any(type(x) not in (float,int) or not isfinite(x) for x in band):
                    return None
                bands.append(band)
            if any(not band or min(band)<=0<=max(band) for band in bands):
                return None
            if bands[0][0]*bands[1][0]<=0:
                return None
        for x,y in zip(_span(by[old]),_span(by[new])):
            votes.add("lower" if x>y else "higher" if x<y else None)
    return votes.pop() if len(votes)==1 else None


def queue(report,ordinary,electric):
    """Find a first inspection and one specialist per objective without unit weights."""
    names=sorted(report["order"])
    if report.get("holds") or len(names)<2:
        return None
    base=report["baseline"]
    reports=[report]
    if "verification" in report:
        audit=report["verification"]
        sub=report.get("refined_subset")
        if (not sub or audit.get("state")!="screen_only" or sub.get("holds")
                or digest(sub)!=audit.get("refinement_sha256")
                or sub["board_sha256"]!=report["board_sha256"]
                or set(sub["order"])!=set(names)):
            return None
        reports.append(sub)
    keep=set(report["retained"])|{base}
    if len(reports)>1:
        keep.update(reports[1]["retained"])
    return order_axes(report,ordinary,electric,reports,keep,{})


def order_axes(report,ordinary,electric,reports,keep,captured):
    names=sorted(report["order"])
    base=report["baseline"]
    families={}
    shifts={}
    missing=[]
    def add(group,k,data):
        if any(data.get(n) is None for n in names):
            missing.append(k)
            return
        # A candidate's regret counts only unequivocally better alternatives.
        bands={n:_span(data[n]) for n in names}
        captured[k]=bands
        regret={n:sum(bands[m][1]<bands[n][0] for m in names) for n in names}
        if any(regret.values()):
            families.setdefault(group,{})[k]=regret
    for k,values in ordinary.items():
        name=k.partition("/")[0]
        family={"dc_uW":"loss","drop_uV":"drop","j_eff_A_mm2":"crowding",
                "board_K":"heat","drive_copper_nH":"drive","copper_partial_pH":"pickup",
                "sense_uV":"sensing","shared_uohm":"shared"}.get(name)
        if family is None:
            continue
        if family in ("drive","pickup"):
            change={n:v for n in names if n!=base and (v:=shift(reports,k,base,n))}
            if change:
                shifts[k]=change
        data=values
        if len(reports)>1:
            sub=reports[-1]
            if k not in sub["measurements"]:
                missing.append(k)
                continue
            fine=dict(zip(sub["order"],sub["measurements"][k],strict=True))
            data={n:[min(_span(values[n])[0],_span(fine[n])[0]),
                     max(_span(values[n])[1],_span(fine[n])[1])] for n in names
                  if values[n] is not None and fine.get(n) is not None}
        add(family,k,data)
    for source,table in electric.items():
        for k,values in table.items():
            if not _risk(k):
                continue
            if len(reports)>1:
                sub=reports[-1]["charge"]
                other=sub["sources"].get(source,{}).get("axes",{}).get(k)
                if other is None:
                    missing.append([source,k])
                    continue
                more=dict(zip(sub["order"],other,strict=True))
                values={n:[min(_span(values[n])[0],_span(more[n])[0]),
                           max(_span(values[n])[1],_span(more[n])[1])] for n in names
                        if values.get(n) is not None and more.get(n) is not None}
            add("electric",repr((source,k)),values)
    def score(n):
        worst=[max(v[n] for v in axes.values()) for axes in families.values()]
        return (max(worst,default=0),sum(worst),n!=base,report["board_sha256"][n],n)
    ordered=sorted(keep,key=score)
    first=ordered[0]
    offers={}
    for family,axes in families.items():
        for k,v in axes.items():
            best=min(ordered,key=lambda n:(v[n],score(n)))
            if v[best]<v[first]:
                offers.setdefault(best,[]).append(k)
    return dict(first=first,alternatives=offers,retain=ordered,unmeasured=missing,
                shifts=shifts,families=sorted(families),
                scope="Inspection order only. Minimize worst then total rank by family using "
                      "separated intervals. Check user priorities, native reports and all warnings. "
                      "Matched endpoint shifts only schedule rechecks, never decide a winner.")
