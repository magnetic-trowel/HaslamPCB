# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Finite menu bargaining between local copper designs and a shared host.

Lengths are mm, powers W. A proposal is provisional until the host reopens
its routed output. The screen ranks changes, never certifies temperatures.
"""
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path

from shapely.geometry import box, Polygon, Point, LineString
from shapely.ops import unary_union

from haslam.stage.integrate import StagePose, board_inside


def agreement_key(choice):
    return sha256(json.dumps(choice,sort_keys=True,allow_nan=False).encode()).hexdigest()


def revision(path, offer, menu):
    """Include boundary conditions, allowed resources, variants and fixed geometry."""
    h = sha256(Path(path).read_bytes())
    for suffix in ('.kicad_pro','.kicad_dru','.haslam_intent.json'):
        sibling = Path(path).with_suffix(suffix)
        if sibling.exists():
            h.update(sibling.read_bytes())
    h.update(json.dumps([offer,menu],sort_keys=True,allow_nan=False).encode())
    return h.hexdigest()


@dataclass
class Bid:
    cell: str
    module: dict
    pose: tuple
    core: object
    feeds: list
    delta: float
    screen: float
    heat: float
    request: object


def frontier(rows):
    """Minimize each reported axis separately."""
    keep = []
    def beats(a,b):
        return all(x<=y for x,y in zip(a,b)) and any(x<y for x,y in zip(a,b))
    for r in rows:
        v = r['vector']
        if any(beats(s['vector'],v) for s in keep):
            continue
        keep = [s for s in keep if not beats(v,s['vector'])]
        keep.append(r)
    return keep


def compromise(rows):
    """Scale-free minimax regret on this archive. No implied electrical limit."""
    limits = [(min(c),max(c)) for c in zip(*(r['vector'] for r in rows))]
    def key(r):
        v = [(x-a)/(b-a) if a!=b else 0 for x,(a,b) in zip(r['vector'],limits)]
        return max(v),sum(v)
    return min(rows,key=key)


class Exchange:
    def __init__(self, path, board, offer, menu):
        self.path,self.board,self.offer,self.menu = Path(path),board,offer,menu
        self.rev = revision(path,offer,menu)
        if offer['film_W_m2K']<=0 or set(offer['planes'])-{'ground','power'}:
            raise ValueError('invalid cooling or plane offer')
        for plane in offer['planes'].values():
            if plane['layer'] not in board.stackup.copper:
                raise ValueError('unavailable plane layer')
        self.inside = board_inside(board)
        self.spaces = {}
        self.cache = {}
        self.rounds = []
        self.archive = []
        if set(menu)!=set(offer['cells']) or not menu:
            raise ValueError("one menu per cell required")
        self.reserved = unary_union([Polygon(p) for p in offer.get('reserved',[])])
        self.free = self.inside.difference(self.reserved)
        if not self.free.is_valid or self.free.is_empty:
            raise ValueError('invalid host allocation')
        for k,variants in menu.items():
            if not variants or len({m['variant'] for m in variants})!=len(variants):
                raise ValueError('expected distinct variants')
            spec = offer['cells'][k]
            if spec['step_mm']<=0 or spec['spread_mm']<0:
                raise ValueError('invalid search or cooling extent')
            for j,m in enumerate(variants):
                for link in spec['links']:
                    role = link['role']
                    if m['nets'][role]!=variants[0]['nets'][role]:
                        raise ValueError('counteroffer changed host connection')
                if m['source']['cell']!=k:
                    raise ValueError('wrong menu')
                sp = StagePose(board,m,immovable=[f.ref for f in board.footprints if f.locked])
                if sp.why:
                    raise ValueError(sp.why)
                self.spaces[k,j] = sp

    def bid(self, cell, j, pose):
        key = (cell,j,pose)
        if key in self.cache:
            return self.cache[key]
        m,sp = self.menu[cell][j],self.spaces[cell,j]
        spec = self.offer['cells'][cell]
        self.cache[key] = None
        if not sp.legal(pose):
            return None
        core = sp.footprint(pose).convex_hull
        if not self.free.covers(core):
            return None
        window = box(*spec['box'])
        delta = core.difference(window).area
        if spec.get('hard_box') and not window.covers(core):
            return None
        feeds = []
        loss = 0.
        for link in spec['links']:
            role = link['role']
            ports = [sp.at(pose,Point(p['x'],p['y'])) for p in m['ports'] if p['net']==role]
            target = Point(link['xy'])
            if not ports:
                raise ValueError('missing module port '+role)
            port = min(ports,key=target.distance)
            access = LineString(link['access']) if 'access' in link else target
            route = LineString([port,target])
            if link.get('max_offset_mm') is not None and access.distance(port)>link['max_offset_mm']:
                return None
            width = link['width_mm']
            if width<=0:
                raise ValueError('invalid feed width')
            cost = link['A']**2 * 1.724e-5 / (width*self.board.stackup.cu_thickness[0])
            cost *= spec.get('route_factor',{}).get(role,1.)
            loss += cost*route.length
            feeds.append((m['nets'][role],route,width,cost,access.distance(port)))
        heat = m['heat_W']
        if heat<0:
            raise ValueError('invalid heat')
        # Optional copper outside the component envelope, clipped at actual
        # exclusions. Never require the entire spreading area for placement.
        request = core.buffer(spec['spread_mm'],join_style='mitre').intersection(self.free)
        result = Bid(cell,m,pose,core,feeds,delta,loss,heat,request)
        self.cache[key] = result
        return result

    def replies(self, cell, iteration, previous, mode, count):
        spec = self.offer['cells'][cell]
        window = box(*spec['box'])
        cx,cy = window.centroid.coords[0]
        # Counteroffers can extend past the provisional window on all sides.
        moves = [(0,0)] if mode=='rigid' else list(product((-1,0,1),repeat=2))
        proposals = []
        for j,m in enumerate(self.menu[cell]):
            if mode in ('rigid','ports') and j:
                break
            sp = self.spaces[cell,j]
            for r in (0,90,180,270):
                shape = sp.footprint((0,0,r)).envelope
                dx,dy = shape.centroid.coords[0]
                x,y = cx-dx,cy-dy
                if previous:
                    x,y = previous.core.envelope.centroid.coords[0]
                    x,y = x-dx,y-dy
                step = spec['step_mm']/(2**iteration)
                for u,v in moves:
                    pose = (round(x+step*u,4),round(y+step*v,4),r)
                    b = self.bid(cell,j,pose)
                    if b:
                        proposals.append(b)
        # Preserve location, package and resource diversity before composing.
        if not proposals:
            return []
        pool = {}
        axes = [lambda b:b.screen, lambda b:b.delta,
                lambda b:-b.request.area,lambda b:sum(f[-1] for f in b.feeds)]
        for axis in axes:
            ordered = sorted(proposals,key=lambda b:(axis(b),b.screen))
            for b in ordered[:max(1,count//len(axes))]:
                pool[id(b)] = b
        for j in range(len(self.menu[cell])):
            choices = [b for b in proposals if b.module is self.menu[cell][j]]
            if choices:
                best = min(choices,key=lambda b:b.screen)
                pool[id(best)] = best
        if previous:
            pool[id(previous)] = previous
        return list(pool.values())

    def compose(self, bids, resource):
        # Hard reservations are simultaneous. Routing and thermal footprints
        # are negotiable and can be shared, unlike module cores.
        if any(a.core.intersects(b.core) for i,a in enumerate(bids) for b in bids[:i]):
            return None
        corridors = []
        displacement = watts = access = 0.
        for b in bids:
            for net,line,w,cost,offset in b.feeds:
                length = line.length
                for a in bids:
                    if a is not b and a.core.intersects(line):
                        entry,exit = map(Point,(line.coords[0],line.coords[-1]))
                        detour = min(entry.distance(Point(p))+exit.distance(Point(p))
                                     for p in a.core.envelope.exterior.coords)
                        displacement += (detour-line.length)*w
                        length += detour-line.length
                corridors.append((net,line.buffer(w/2)))
                watts += length*cost
                access += offset
        for i,(net,g) in enumerate(corridors):
            displacement += sum(g.intersection(other).area for n,other in corridors[:i] if n!=net)
        return dict(bids=bids,feed=watts,room=displacement,access=access,resource=resource)

    def price(self, group):
        bids = group['bids']
        resource = group['resource']
        # Reduced screening model: lateral copper sheet conduction into an
        # air-cooled patch. Shared regions receive the sum of local fluxes.
        # This is a ranking estimate. Direct evaluation uses the final fills.
        h = self.offer['film_W_m2K']
        foil = self.board.stackup.cu_thickness
        masks = []
        zones = []
        for b in bids:
            area = b.core
            if resource=='spread':
                area = b.request
                zones.append(('B.Cu',b.module['nets']['gnd'],area))
            if resource in ('ground','both') and self.offer['planes']['ground']['net']==b.module['nets']['gnd']:
                area = self.free
            masks.append(area)
        for key in ('ground','power'):
            if resource in (key,'both'):
                plane = self.offer['planes'][key]
                zones.append((plane['layer'],plane['net'],self.free))
        used = {}
        for layer,net,g in zones:
            if any(l==layer and n!=net and g.intersection(other).area>0
                   for (l,n),other in used.items()):
                return None
            used[layer,net] = g.union(used[(layer,net)]) if (layer,net) in used else g
        temps = []
        for i,b in enumerate(bids):
            g = masks[i]
            flux = sum(a.heat*g.intersection(s).area/s.area for a,s in zip(bids,masks))
            # One sheet spreading resistance from core to equivalent patch radius.
            resistance = math.log(g.area/b.core.area)/(4*math.pi*390*foil[-1]*.001)
            temps.append(self.offer['ambient_C']+flux*1e6/(2*h*g.area)+resistance*b.heat)
        # A plane can spread a feed only if it serves that actual net.
        benefit = 0.
        for b in bids:
            for net,line,width,cost,_ in b.feeds:
                for (layer,n),g in used.items():
                    if n==net and g.covers(line):
                        benefit += cost*line.length*(1-width/max(width, math.sqrt(g.area)))
                        break
        area = sum(g.area for g in used.values())
        internal = sum(b.module['internal_W'] for b in bids)
        group.update(zones=used,temperatures=temps,vector=[
            internal+group['feed']-benefit,max(temps),group['room'],
            sum(b.delta for b in bids),group['access'],area])
        return group

    def describe(self, row):
        return dict(resource=row['resource'], vector=row['vector'],
                    cells={b.cell:dict(variant=b.module['variant'],pose=b.pose,
                        extra_core_mm2=b.delta,estimated_C=t,
                        access_error_mm=[f[-1] for f in b.feeds],
                        requested_cooling_bounds=b.request.bounds,
                        ports=[list(f[1].coords[0]) for f in b.feeds])
                        for b,t in zip(row['bids'],row['temperatures'])})

    def search(self, mode='full', rounds=3, count=12, limit=256):
        if mode not in ('full','ports','rigid') or rounds<1:
            raise ValueError('invalid exchange')
        cells = sorted(self.menu)
        previous = {}
        seen = set()
        options = ['none']
        if mode=='full':
            if self.offer.get('allow_spread'):
                options.append('spread')
            options.extend(self.offer['planes'])
            if {'power','ground'} <= self.offer['planes'].keys():
                options.append('both')
        for r in range(rounds if mode!='rigid' else 1):
            pools = [self.replies(k,r,previous.get(k),mode,count) for k in cells]
            new = []
            for bids in product(*pools):
                key = tuple((b.module['variant'],b.pose) for b in bids)
                if key in seen:
                    continue
                seen.add(key)
                group = self.compose(bids,'none')
                if group:
                    for resource in options:
                        item = self.price(dict(group,resource=resource))
                        if item:
                            new.append(item)
                if len(seen)>=(r+1)*limit:
                    break
            self.archive = frontier(self.archive+new)
            if not self.archive:
                raise ValueError('no feasible reply found within search budget')
            winner = compromise(self.archive)
            self.rounds.append(dict(candidates=len(new),front=len(self.archive),choice=self.describe(winner)))
            previous = {b.cell:b for b in winner['bids']}
            if not new:
                break
        return winner

    def reopen(self, agreement, observed):
        """Reprice the next round from the host's routed, verified response.

        Use one multiplier per board net so a shared return is counted once.
        Move the preferred envelope toward the costly terminals, but leave
        hard reservations untouched. Temperatures inform optional thermal bids.
        """
        from copy import deepcopy
        if agreement['revision']!=self.rev or observed.get('revision')!=self.rev:
            raise ValueError('stale route feedback')
        if observed.get('agreement_key')!=agreement_key(agreement['chosen']):
            raise ValueError('wrong counteroffer')
        if observed.get('rejected') or observed.get('errors') or observed.get('open') or observed.get('parity'):
            raise ValueError('infeasible route; keep the last verified archive')
        direct = observed['solves'][-1]
        request = deepcopy(self.offer)
        choice = agreement['chosen']
        predicted = {}
        for k,s in request['cells'].items():
            m = self.menu[k][0]
            for a,link in zip(choice['cells'][k]['ports'],s['links'],strict=True):
                n = m['nets'][link['role']]
                W = math.dist(a,link['xy'])*link['A']**2*1.724e-5/(link['width_mm']*self.board.stackup.cu_thickness[0])
                predicted[n] = predicted.get(n,0)+W
        for k,s in request['cells'].items():
            m = self.menu[k][0]
            weights = []
            s['route_factor'] = {}
            for link in s['links']:
                role = link['role']
                net = m['nets'][role]
                actual = direct['dc_W'][net]
                if predicted[net]>0:
                    s['route_factor'][role] = actual/predicted[net]
                weights.append(actual)
            if not s.get('hard_box') and sum(weights)>0:
                x,y = box(*s['box']).centroid.coords[0]
                tx,ty = [sum(w*l['xy'][i] for w,l in zip(weights,s['links']))/sum(weights)
                         for i in (0,1)]
                gain = min(.5,s['step_mm']/max(math.hypot(tx-x,ty-y),1e-9))
                dx,dy = (tx-x)*gain,(ty-y)*gain
                s['box'] = [a+b for a,b in zip(s['box'],(dx,dy,dx,dy))]
                for l in s['links']:
                    if 'access' in l and 'max_offset_mm' not in l:
                        l['access'] = [[u+dx,v+dy] for u,v in l['access']]
            # Spreading area scales as inverse surface flux in the film limit.
            rise = direct['temps'][m['anchor']['ref']]-request['ambient_C']
            estimate = choice['cells'][k]['estimated_C']-request['ambient_C']
            if estimate>0 and rise>0:
                s['spread_mm'] *= math.sqrt(rise/estimate)
        request['feedback'] = dict(revision=self.rev,previous=choice,
                                   peak_C=direct['peak_C'],measured_W=direct['dc_W'])
        return Exchange(self.path,self.board,request,self.menu)

    def commit(self, choice, dest):
        if revision(self.path,self.offer,self.menu)!=self.rev:
            raise ValueError('stale host or module revision')
        if not any(row is choice for row in self.archive):
            raise ValueError('unrecognized proposal')
        dest = Path(dest)
        dest.mkdir(parents=True,exist_ok=False)
        for i,b in enumerate(choice['bids']):
            module = dict(b.module,agreement=dict(pose=b.pose,revision=self.rev))
            (dest/f'{i}.module.json').write_text(json.dumps(module))
        zones = []
        for (layer,net),shape in choice['zones'].items():
            for piece in getattr(shape,'geoms',[shape]):
                if piece.area:
                    zones.append(dict(layer=layer,net=net,outline=list(piece.exterior.coords)[:-1],
                                      holes=[list(h.coords)[:-1] for h in piece.interiors]))
        report = dict(revision=self.rev,request=self.offer,search=self.rounds,
                      chosen=self.describe(choice),zones=zones,cache_entries=len(self.cache),
                      axes=['screen_W','estimated_C','displaced_mm2','extra_core_mm2','access_mm','plane_mm2'],
                      evidence='screen only; requires routing, refill and direct verification',
                      frontier=[self.describe(r) for r in self.archive])
        (dest/'agreement.json').write_text(json.dumps(report,indent=1))
        return report


def verified_archive(results):
    """Keep both point and mesh-sensitive fronts across routed alternatives.

    Mesh deltas indicate sensitivity, not a rigorous error bound. Never
    replace an incumbent with an unverified prediction or a failed route.
    """
    rows = []
    for name, report in results.items():
        if report['errors'] or report['open'] or report['parity']:
            continue
        if report.get('rejected'):
            continue
        samples = report.get('solves', [])
        if len(samples)<2:
            continue
        a,b = samples[-2:]
        v = [b['total_W'], b['peak_C']]
        delta = [abs(x-y) for x,y in zip(v,[a['total_W'],a['peak_C']])]
        if not all(map(math.isfinite,v+delta)) or min(a['total_W'],v[0])<0:
            continue
        rows.append(dict(name=name,vector=v,delta=delta))
    if not rows:
        return dict(recommended=None,front=[],sensitive=[],rows=[])
    def separates(a,b):
        upper = [x+d for x,d in zip(a['vector'],a['delta'])]
        lower = [x-d for x,d in zip(b['vector'],b['delta'])]
        return all(x<=y for x,y in zip(upper,lower)) and upper!=lower
    keep = frontier(rows)
    return dict(recommended=compromise(keep)['name'],front=[r['name'] for r in keep],
                sensitive=[r['name'] for r in rows if not any(separates(a,r) for a in rows)],
                rows=rows)
