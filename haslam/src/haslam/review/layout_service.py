# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate pin-service intent to reviewable, electrically checked hypotheses.

Source data is the circuit, not the original coordinates. A pose can break
ties in an opt-in experiment. It never changes a designer's assignment.
"""
from collections import defaultdict
import math

from haslam.board.transform import pad_xy


class Service:
    """Index unique copper terminals once. Multi-land pin numbers need a contact model."""

    def __init__(self, board, request, held, drive, checks):
        if not isinstance(request, dict) or request.keys()-{"targets", "suggest", "exclude", "on_invalid", "opens"}:
            raise ValueError("service accepts targets, suggest, exclude, opens and on_invalid")
        fault = request.get("on_invalid","reject")
        if fault not in ("reject","hold"):
            raise ValueError("on_invalid must be reject or hold")
        opens = request.get("opens",[])
        if (not isinstance(opens,list) or not all(isinstance(n,str) and n in board.nets and n for n in opens)
                or len(set(opens))!=len(opens)):
            raise ValueError("service.opens must name distinct existing nets")
        self.opens = set(opens)
        self.suggest = request.get("suggest",False)
        if type(self.suggest) is not bool:
            raise ValueError("service.suggest must be a boolean")
        targets = request.get("targets",{})
        exclude = request.get("exclude",[])
        if not isinstance(targets,dict) or not isinstance(exclude,list) or not all(
                isinstance(n,str) for n in exclude):
            raise ValueError("service needs a targets object and an exclude list")
        self.pins = {}
        self.parts = {}
        self.many = defaultdict(list)
        by_ref = defaultdict(list)
        by_pin = defaultdict(list)
        layers = {k for k in board.layers if k.endswith('.Cu')} | {'F.Cu','B.Cu'}
        for f in board.footprints:
            by_ref[f.ref].append(f)
            for p in f.pads:
                if p.number:
                    by_pin[f.ref+"."+p.number].append((f,p))
        self.rejected = {}
        for key, pairs in by_pin.items():
            if len(pairs)!=1:
                self.rejected[key] = "multiple lands"
                continue
            f,p = pairs[0]
            if (len(by_ref[f.ref])!=1 or not p.net or p.kind=="np_thru_hole" or
                    not layers.intersection(p.layers) or "dnp" in f.attrs):
                self.rejected[key] = "no unique populated copper terminal"
                continue
            self.pins[key] = (f,p)
            if len(f.pads)>2:
                self.many[p.net].append(key)
        if set(exclude)-set(by_ref) or set(exclude)&targets.keys() or len(set(exclude))!=len(exclude):
            raise ValueError("exclude distinct known parts absent from targets")
        self.skipped = {}
        leave = set(held)|set(exclude)
        for name,parts in sorted(by_ref.items()):
            if name in leave or len(parts)!=1:
                continue
            f = parts[0]
            if len(f.pads)!=2:
                continue
            keys = sorted(name+"."+p.number for p in f.pads)
            if not all(k in self.pins for k in keys) or len({self.pins[k][1].net for k in keys})!=2:
                self.skipped[name] = "requires two distinct nets and unique populated contacts"
                continue
            self.parts[name] = keys
        self.named = {}
        self.invalid = {}

        def validate(name, peers):
            if name not in self.parts:
                raise ValueError("service target must be a movable two-terminal part: "+name)
            if not isinstance(peers,list) or not 1<=len(peers)<=2 or not all(
                    isinstance(peer,str) and peer in self.pins for peer in peers):
                raise ValueError("name one or two unique physical peer pins for "+name)
            matches = {}
            for peer in peers:
                f,p = self.pins[peer]
                match = [k for k in self.parts[name] if self.pins[k][1].net==p.net]
                if f.ref==name or len(match)!=1 or match[0] in matches:
                    raise ValueError("expected distinct same-net external contacts for "+name)
                matches[match[0]] = peer
            return matches

        if not all(isinstance(n,str) and n for n in targets):
            raise ValueError("name the part to assign")
        for name,peers in sorted(targets.items()):
            try:
                self.named.update(validate(name,peers))
            except ValueError as exc:
                if fault!="hold":
                    raise
                # Never guess a replacement for a rejected assignment.
                self.invalid[name] = str(exc)
                self.parts.pop(name,None)
        if not self.named and not self.suggest and not self.invalid:
            raise ValueError("give service.targets or enable suggestions")
        self.mates = defaultdict(set)
        if self.suggest:
            for path in [drive,*(d.get("drive",[]) for d in checks.get("loops",{}).values()),
                         *(d.get("receiver",[]) for d in checks.get("loops",{}).values())]:
                if not isinstance(path,list):
                    raise ValueError("service requires lists of loop triples")
                for leg in path:
                    if (not isinstance(leg,(tuple,list)) or len(leg)!=3 or
                            not all(isinstance(s,str) for s in leg)):
                        raise ValueError("service requires [net,pin,pin] loop triples")
                    n,a,b = leg
                    if a in self.pins and b in self.pins and a!=b and all(
                            self.pins[k][1].net==n for k in (a,b)):
                        self.mates[a].add(b)
                        self.mates[b].add(a)

    def _options(self, k):
        if k in self.named:
            return [self.named[k]],"declared"
        if not self.suggest:
            return [],"unassigned"
        if self.mates[k]:
            return sorted(self.mates[k]),"probe"
        f,p = self.pins[k]
        # One affirmative responsibility does not imply a second one.
        # Complete an authored pair only at a unique pad of the same
        # package. A second explicitly observed contour still has priority.
        owners = {self.pins[self.named[pin]][0].ref for pin in self.parts[f.ref] if pin in self.named}
        if owners:
            peers = [m for m in self.many[p.net] if self.pins[m][0].ref in owners
                     and f.side+".Cu" in self.pins[m][1].layers]
            return (peers,"same package") if len(peers)==1 else ([],"unassigned")
        # Common ground alone is not a pairing. A candidate is a geometric
        # alternative for a physically reachable, same-net package pad.
        return sorted(m for m in self.many[p.net]
                      if f.side+".Cu" in self.pins[m][1].layers),"same net"

    def catalog(self):
        """No absolute coordinates. Intern shared rails once per board."""
        peers,groups = {}, {}
        for name,keys in self.parts.items():
            choices = {}
            for k in keys:
                options,why = self._options(k)
                if options:
                    net = self.pins[k][1].net
                    if why=="same net":
                        label = (net,self.pins[k][0].side)
                        index = peers.setdefault(label,dict(net=net,id=len(peers),pins=options))
                        choices[k] = dict(pool=index["id"])
                    else:
                        choices[k] = {why:options}
            if choices:
                groups[name] = choices
        return dict(pools=list(peers.values()),parts=groups,skipped=self.skipped,rejected=self.invalid,
                    note="Possible same-net peers only. Confirm the served pin and its return. "
                         "Use service.targets, or enable provisional alternatives with service.suggest.")

    def _xy(self, key, poses):
        f,p = self.pins[key]
        return pad_xy(f,p,*poses.get(f.ref,(f.x,f.y,f.rot)))

    def spans(self, poses):
        """Use only shared, explicit targets when comparing different proposals."""
        return {k:math.dist(self._xy(k,poses),self._xy(peer,poses))
                for k,peer in sorted(self.named.items())}

    def resolve(self, poses):
        groups, audit = [], {}
        for name,keys in self.parts.items():
            assignments = []
            for k in keys:
                options,why = self._options(k)
                if not options:
                    continue
                at = self._xy(k,poses)
                selected = min(options,key=lambda p:(math.dist(at,self._xy(p,poses)),p))
                audit[k] = dict(peer=selected,basis=why,options=len(options))
                assignments.append([k,selected])
            if assignments:
                groups.append(dict(part=name,connections=assignments))
        return groups,audit

    def exits(self, trial):
        """Compare one parent's exit witnesses using exactly the same stationary contacts."""
        if not self.opens:
            return

        def blocked(v):
            hits = set()
            for row in v.get("exit_witnesses",()):
                k = row["pin"]
                # Multiland contacts cannot be attributed unambiguously.
                if k not in self.pins or self.pins[k][1].net not in self.opens:
                    continue
                for role in ("track","via"):
                    if row.get(role+"_blockers"):
                        hits.add((self.pins[k][1].net,k,row["layer"],role))
            return hits
        before,after = blocked(trial["baseline"]),blocked(trial["estimates"])
        trial["exit_change"] = dict(cleared=sorted(map(list,before-after)),
                                    crowded=sorted(map(list,after-before)),
                                    still_blocked=sorted(map(list,after&before)),
                                    opens=sorted(self.opens),
                                    scope="Placement witnesses on reported open nets only. Check native routes.")
