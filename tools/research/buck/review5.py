# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind a separately reviewed subset of the offline intake to the M5 coupon."""
import argparse
import hashlib
import json
import numpy as np
from scipy.interpolate import RegularGridInterpolator

from electro5 import fixture,verify
from intake import intake,M5_TABLES,BANK_REQUESTS
from switch5 import Switching,attach
from sweep_banks5 import Sweeps
from thermal46 import HeatEngine
from parts5 import Biased,Candidate
from study import brief


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


class Table:
    def __init__(self,key,rows):
        self.key = key
        axes,outputs,_ = M5_TABLES[key]
        if key=='channels':
            if any(row['drive_V']!=5 or row['statistic_text']!='typical' for row in rows):
                raise ValueError("need typical channel data at 5 V drive")
        if key.endswith('.bias'):
            for name in (('Hz',) if key=='L1.bias' else ('Hz','stimulus_Vrms')):
                if len({r[name] for r in rows})!=1 or rows[0][name]<=0:
                    raise ValueError("mixed or invalid bias test conditions")
        points = {tuple(r[k] for k in axes):[r[k] for k in outputs] for r in rows}
        self.axes = tuple(np.unique([r[k] for r in rows]) for k in axes)
        if key=='L1.bias' and (self.axes[1][0]!=0 or len(self.axes[1])<2):
            raise ValueError("inductance must start at zero current and span the orbit")
        shape = tuple(map(len,self.axes))
        if len(points)!=len(rows) or np.prod(shape,dtype=object)!=len(rows):
            raise ValueError("duplicate or incomplete grid for "+key)
        values = np.array([points[k] for k in sorted(points)],float).reshape(*shape,len(outputs))
        if np.any(values[...,0]<=0) or (key=='channels' and np.any(values<=0)):
            raise ValueError("nonpositive electrical characteristic")
        self.interpolate = RegularGridInterpolator(self.axes,values,bounds_error=True)

    def __call__(self,*point):
        try:
            value = self.interpolate(np.asarray(point,float))
        except ValueError as exc:
            raise ValueError(f"{self.key} outside reviewed domain at {point}") from exc
        if not np.isfinite(value).all():
            raise ValueError("invalid interpolation for "+self.key)
        return value[0]


def prepare(study,reply):
    """Review is a separate input. A digest detects changes, not reviewer identity."""
    request = intake(study,reply)
    base = brief()
    for k in ('required','candidate','intake'):
        if study.get(k)!=base[k]:
            raise ValueError("only the M5 reference BOM, topology and operating range are supported")
    items = {}
    for key in request['awaiting_review']:
        answer = reply['answers'][key]
        if (key in M5_TABLES or key in BANK_REQUESTS or key=='joint_contacts') and answer['kind'] in ('vendor','measured'):
            items[key] = dict(sha256=digest(answer),apply=False)
    return dict(schema='haslam.buck-review/1',study_sha256=reply['study_sha256'],items=items)


class Reviewed:
    def __init__(self,study,reply,review):
        expected = prepare(study,reply)
        if (not isinstance(review,dict) or set(review)!=set(expected)
                or review['schema']!=expected['schema']
                or review['study_sha256']!=expected['study_sha256']
                or not isinstance(review['items'],dict)
                or set(review['items'])!=set(expected['items'])):
            raise ValueError("stale or unsupported review")
        self.tables = {}
        self.applied = {}
        for key,item in review['items'].items():
            if (not isinstance(item,dict) or type(item.get('apply'))!=bool
                    or item!=dict(expected['items'][key],apply=item['apply'])):
                raise ValueError("changed evidence for "+key)
            if item['apply']:
                a = reply['answers'][key]
                if key in M5_TABLES:
                    self.tables[key] = Table(key,a['rows'])
                self.applied[key] = dict(sha256=item['sha256'],
                                         **{k:v for k,v in a.items() if k!='rows'})
        selected = BANK_REQUESTS.intersection(self.applied)
        self.sweeps = None
        if selected:
            if selected!=BANK_REQUESTS or {'C1.bias','C6.bias'}.intersection(self.tables):
                raise ValueError("select both swept banks and mounts without extra bias correction")
            self.sweeps = Sweeps(reply['answers'])
        if not self.applied:
            raise ValueError("no reviewed curves selected")
        self.unapplied = sorted(set(reply['answers'])-set(self.applied))
        self.study_sha256 = expected['study_sha256']

    def __call__(self,**kwargs):
        return ReviewedEngine(self.tables,self.sweeps,**kwargs)


class ReviewedEngine(Candidate):
    def __init__(self,tables,sweeps=None,**kwargs):
        super().__init__(**kwargs)
        self.tables = tables
        self.sweeps = sweeps
        if sweeps is not None:
            self.levels = Switching.levels

    def device(self,model,vin):
        b = super().device(model,vin)
        params = vars(b).copy()
        ic,l,ci,co = self.local_C
        if 'channels' in self.tables:
            params['high'],params['low'] = self.tables['channels'](ic,b.load)
        curve = None
        if 'L1.bias' in self.tables:
            table = self.tables['L1.bias']
            amps = table.axes[1]
            henry = np.array([table(l,i)[0] for i in amps])
            params['choke'] = henry[0]*1e9
            curve = np.column_stack((amps,henry/henry[0]))
        if 'C1.bias' in self.tables:
            params['cin'] = 100.+2e9*self.tables['C1.bias'](ci,vin)[0]
        if 'C6.bias' in self.tables:
            params['cout'] = 2e9*self.tables['C6.bias'](co,b.target)[0]
        if 'L1.loss' in self.tables:
            params['winding'] = self.series
        self.circuit = Biased(curve=curve,**params)
        if self.sweeps is not None:
            self.circuit = attach(self.circuit,self.sweeps(vin,b.target,ci,co))
        return self.circuit

    def solve(self,layout,level,vin=13.):
        def trial(layout,level,vin):
            if self.sweeps is None:
                return Candidate.solve(self,layout,level,vin)
            row,h = HeatEngine.solve(self,layout,level,vin)
            row.update(branch_rms_A=h.branch_rms,devices_C=list(self.local_C))
            return row,h
        if 'L1.loss' not in self.tables:
            return trial(layout,level,vin)
        # Iterate a power-equivalent series R using the actual current moment.
        # A new temperature starts at the middle of the supplied ripple range.
        loss = self.tables['L1.loss']
        def lookup(ripple):
            return loss(self.local_C[1],5/3.32,ripple,500000.)
        dc,ac,core = lookup(np.median(loss.axes[2]))
        self.series = dc+(ac+core)/(5/3.32)**2
        for _ in range(12):
            row,h = trial(layout,level,vin)
            dc,ac,core = lookup(row['peak_A']-row['valley_A'])
            total = h.parts['L1.winding']
            i2 = total/self.series
            target = dc+(ac+core)/i2
            if abs(target/self.series-1)<1e-6 and abs(total-dc*i2-ac-core)<1e-8:
                # Preserve the exact electrical total through the split.
                extra = total-dc*i2
                if ac+core>0:
                    if extra<0:
                        self.series = target
                        continue
                    h.parts.update({'L1.winding':dc*i2,'L1.ac':extra*ac/(ac+core),
                                    'L1.core':extra*core/(ac+core)})
                return row,h
            self.series = target
        raise ArithmeticError("unresolved magnetic loss feedback")


def joint_report(engine,reply,path,level):
    from joint5 import Joint
    if engine.sweeps is None or 'joint_contacts' not in engine.applied:
        raise ValueError("joint model requires reviewed terminal sweeps and joint_contacts")
    if 'L1.loss' in engine.tables:
        raise ValueError("joint model does not yet support the extra magnetic loss iteration")
    rows = reply['answers']['joint_contacts']['rows']
    contacts = {p['ref_text']:p['thermal_K_per_W'] for p in rows}
    if len(contacts)!=len(rows):
        raise ValueError("duplicate contact")
    def provider(vin,vout,temps):
        return engine.sweeps(vin,vout,temps,temps)
    job = Joint(path,provider=provider,contacts=contacts,factory=lambda:ReviewedEngine(engine.tables))
    cases = []
    for v in (11.,13.,15.):
        row = job.run(v,level)
        row['peak_surface_C'] = float(row.pop('surface').max())
        row.pop('metrics')
        row.pop('state')
        cases.append(row)
    return dict(status='exploration_only',study_sha256=engine.study_sha256,
                applied=engine.applied,unapplied=engine.unapplied,
                board_sha256=job.digest,ambient_C=25.,h_W_m2K=40.,
                bank_fit_errors={k:m.error for k,m in engine.sweeps.models.items()},
                cases=cases,hardware_validated=False)


def run(study,reply,review,level,mount_board=None,joint_board=None):
    engine = Reviewed(study,reply,review)
    if joint_board:
        if mount_board:
            raise ValueError("select one extraction method")
        return joint_report(engine,reply,joint_board,level)
    if 'joint_contacts' in engine.applied:
        raise ValueError("joint_contacts requires --joint-board")
    if mount_board:
        from mount5 import Mounted,PORTS,extract
        if engine.sweeps is None:
            raise ValueError("PCB mounts require reviewed terminal sweeps")
        engine.sweeps = Mounted(engine.sweeps,[extract(mount_board,*p) for p in PORTS])
    board = fixture()
    cases = []
    for v in (11.,13.,15.):
        row = verify(board,v,level=level,engine=engine)
        row['peak_surface_C'] = float(row.pop('surface').max())
        cases.append(row)
    return dict(status='exploration_only',study_sha256=engine.study_sha256,
                applied=engine.applied,unapplied=engine.unapplied,
                mount_board_sha256=getattr(engine.sweeps,'digest',None),
                default_tables=sorted(set(M5_TABLES)-set(engine.tables)-
                                      ({'C1.bias','C6.bias'} if engine.sweeps else set())),
                bank_fit_errors=({k:m.error for k,m in engine.sweeps.models.items()}
                                 if engine.sweeps else None),
                cases=cases,hardware_validated=False)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study')
    p.add_argument('--joint-board',help='Two-layer KiCad coupon with all eight joint paths')
    p.add_argument('--mount-board',help='KiCad board with J1/J2 bus pairs and bare capacitor sweeps')
    p.add_argument('--answers',required=True)
    p.add_argument('--review',help='Without a review, emit a disabled template only')
    p.add_argument('--level',choices=['screen','refine','final'],default='screen')
    args = p.parse_args()
    study,reply = brief(args.study),brief(args.answers)
    result = (prepare(study,reply) if not args.review
              else run(study,reply,brief(args.review),args.level,args.mount_board,args.joint_board))
    print(json.dumps(result,default=lambda x:x.tolist(),allow_nan=False,indent=2))
