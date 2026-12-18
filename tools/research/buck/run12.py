# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind fresh runs to their evidence and materialize the selected network."""
import csv
import json
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter

from audit12 import audit
from catalog9b import Choice,build,records
from design12 import DOMAIN,CONTROLLERS,METRICS,FILES
from fresh12 import generate_run,scenarios,asdict,write,digest,inspect
from fab11 import shape_board,Process


def version():
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        if not path.name.startswith('test_'):
            h.update(path.name.encode())
            h.update(path.read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def seal(out,summary,stages,revision,*,accelerated=False):
    started = perf_counter()
    names = [k for k in summary['names'] if k]
    if any(not re.fullmatch('[di][0-9]{3}',k) for k in names):
        raise ValueError('invalid board name')
    if not names:
        raise ValueError('no completed layouts, inspect failed attempts')
    if revision!=version():
        raise ValueError('implementation changed during run')
    expected = [dict(process=asdict(p),cards=[asdict(c) for c in cs]) for p,cs in scenarios()]
    if json.loads(json.dumps(summary['scenarios']))!=json.loads(json.dumps(expected)):
        raise ValueError('scenario mismatch')
    files = ['run.json','audit.json']
    if accelerated:
        report = read(out/'selection.json')
        if (set(report['verified'])|set(report['witnesses'])!=set(names) or
                set(report['verified']) & set(report['witnesses'])):
            raise ValueError('incomplete adaptive search')
        records = [read(out/(name+'.json')) for name in names]
        controls = [r['direct'] for r in records if 'direct' in r]
        from optimize11 import VIEWS
        from decide11 import project
        views = list(VIEWS) if report.get('verify_margins') else ['power','thermal']
        rows = {r['name']+'/'+k:v for r in records if 'direct' in r for k,v in r['direct']['results'].items()}
        a = dict(layouts=len(records),designs=sum(len(r['fast']['results']) for r in records),
                 resolved=all(r['fast'].get('resolved',False) for r in records),
                 direct_layouts=len(controls),direct_designs=sum(len(c['results']) for c in controls),
                 rejected=sum(bool(r['reasons']) for c in controls for r in c['results'].values()),
                 fronts={v:sorted(project(rows,VIEWS[v])['front']) for v in views},
                 max_error=report['screen_error'],release=False)
        a['conditions'] = sum(len(b['cards'])*3 for b in summary['scenarios'])*a['designs']
        write(out/'audit.json',a)
        files.extend(['selection.json','generation.json'])
    else:
        audit(out,names)
        files.append('comparison.csv')
    files.extend(f.name for f in out.glob('*.failed'))
    files += [n+suffix for n in names for suffix in ('.json','.routes','.kicad_pcb')]
    manifest = dict(schema='haslam.fresh-buck/1',domain=DOMAIN,stages=stages,solver=revision,
                    challenge=FILES['buck-m11-challenges.json'],release=False,
                    accelerated=accelerated,files={f:digest(out/f) for f in files},audit_s=perf_counter()-started)
    write(out/'manifest.json',manifest)
    return manifest


def prepare(out,controller,fresh,*,accelerated=False,verify_margins=False):
    stages = [s for s,c in CONTROLLERS.items() if not controller or controller==c]
    revision = version()
    if fresh:
        if accelerated:
            from accelerate12 import generate
            summary = generate(out,stages,verify_margins=verify_margins)
        else:
            summary = generate_run(out,stages)
        manifest = seal(out,summary,stages,revision,accelerated=accelerated)
    else:
        manifest = read(out/'manifest.json')
        if (manifest.get('schema')!='haslam.fresh-buck/1' or manifest['solver']!=revision
                or manifest['domain']!=DOMAIN or not set(stages)<=set(manifest['stages'])
                or manifest['challenge']!=FILES['buck-m11-challenges.json']):
            raise ValueError('stale run or missing architecture')
        for name in ('run.json','audit.json','selection.json' if manifest.get('accelerated') else 'comparison.csv'):
            check(out,manifest,name)
        summary = read(out/'run.json')
    return Run(out,manifest,summary)


def check(out,manifest,name):
    if Path(name).name!=name or manifest['files'].get(name)!=digest(out/name):
        raise ValueError('changed run artifact')


class Run:
    def __init__(self,out,manifest,summary):
        self.out,self.manifest,self.summary = out,manifest,summary
        self.audit = read(out/'audit.json')
        self.revision = digest(out/'manifest.json')
        self.extra = {}
        self.boundary = {}

    def complete(self,controller):
        """Explicit requests beyond the verified frontier need the remaining direct solves."""
        if not self.manifest.get('accelerated'):
            return
        from concurrent.futures import ProcessPoolExecutor
        from verify12 import verify
        pending = read(self.out/'selection.json')['witnesses']
        tasks = []
        folder = self.out/'supplement'/self.revision
        folder.mkdir(parents=True,exist_ok=True)
        for n in pending:
            data = read(self.out/(n+'.json'))
            if controller and CONTROLLERS[data['choice']['stage']]!=controller:
                continue
            path = folder/(n+'.json')
            if not path.exists():
                tasks.append((self.out,n))
                continue
            item = read(path)
            if (item['board']!=data['sha'] or item['manifest']!=self.revision or
                    item['digest']!=hashlib.sha256(json.dumps(item['result'],allow_nan=False).encode()).hexdigest()):
                raise ValueError('stale supplementary result')
            self.extra[n] = item['result']
        if tasks:
            with ProcessPoolExecutor(self.summary['workers']) as executor:
                for n,result in executor.map(verify,tasks):
                    checksum = hashlib.sha256(json.dumps(result,allow_nan=False).encode()).hexdigest()
                    with TemporaryDirectory(dir=folder) as temp:
                        path = Path(temp)/(n+'.json')
                        write(path,dict(board=self.manifest['files'][n+'.kicad_pcb'],manifest=self.revision,
                                        digest=checksum,result=result))
                        path.replace(folder/path.name)
                    self.extra[n] = result

    def population(self,limits=None,controller=None):
        # A near-limit reference replacement can invalidate any pruning
        # witness. Recover all suppressed layouts for constrained requests.
        if limits and self.audit.get('resolved') and self.manifest.get('accelerated'):
            self.complete(controller)
        for name in self.summary['names']:
            if not name:
                continue
            for suffix in ('.json','.routes','.kicad_pcb'):
                check(self.out,self.manifest,name+suffix)
            data = read(self.out/(name+'.json'))
            direct = data.get('direct',self.extra.get(name))
            if direct is None and self.manifest.get('accelerated'):
                continue
            if limits and self.audit.get('resolved') and (not controller or
                    controller==CONTROLLERS[data['choice']['stage']]):
                from verify12 import near_limit
                if any(near_limit(r['metrics'],limits) for r in direct['results'].values()):
                    if name not in self.boundary:
                        from fresh12 import solve
                        job = self.out/(name+'.kicad_pcb'),data['sha'],data['stack'],Choice(**data['choice'])
                        self.boundary[name] = solve(job,True)
                    direct = self.boundary[name]
            for k,v in direct['results'].items():
                if v['reasons']:
                    continue
                q = Choice(**v['choice'])
                if q.key!=k:
                    raise ValueError('component mismatch')
                m = {a:v['metrics'][a] for a in METRICS if v['metrics'].get(a) is not None}
                fast = data['fast']['results'][k]['metrics']
                row = dict(sha256=data['sha'],pilot='False',**{'screen_'+a:fast[a] for a in m})
                yield name+'/'+k,(q,m,row)

    def describe(self,base):
        a = self.audit
        base.update(method='M12b generated layouts, direct electrothermal ranking',
                    run_sha256=self.revision,
                    coverage=dict(vin_V=[11,13,15],builds=len(self.summary['scenarios']),
                                  conditions_per_design=a['conditions']//a['designs'],
                                  designs=a['designs'],layouts=a['layouts'],hardware=False,
                                  rejected=a['rejected'],failed_layouts=self.summary['names'].count(None),
                                  checks=['KiCad refill for pours, DRC and connectivity','paired numerical audit']))
        base['uncertainty'].append('Two selected fabrication cases with different component draws. Research footprints.')
        if self.manifest.get('accelerated'):
            base['method'] = 'M12c stress screening, two evolutionary rounds, direct finalist ranking'
            coverage = base['coverage']
            coverage.update(screen_conditions_per_design=18,
                            verified_views=list(a['fronts']),
                            direct_layouts=a['direct_layouts']+len(self.extra),
                            direct_designs=a['direct_designs']+sum(len(r['results']) for r in self.extra.values()))
            coverage['rejected'] += sum(bool(v['reasons']) for r in self.extra.values() for v in r['results'].values())
            coverage['direct_conditions_per_design'] = coverage.pop('conditions_per_design')
            coverage['checks'][-1] = 'Direct checks of contenders and sampled screen error'
            base['uncertainty'].append('Screening uses observed errors. Counts and rankings cover directly checked survivors.')
            if a.get('resolved'):
                base['method'] = 'M12e geometry search, M12d full-resolution stressed build and selective nominal completion'
                coverage['boundary_QR_checks'] = len(self.boundary)
                coverage['checks'][-1] = 'Cycle reduction, direct KKT and uniform thermal mesh. M12c numerical guards.'

    def export(self,key,d):
        start = perf_counter()
        name = key.split('/')[0]
        info = read(self.out/(name+'.json'))
        direct = self.boundary.get(name,info.get('direct',self.extra.get(name)))
        if not direct or d.key not in direct['results'] or direct['results'][d.key]['reasons']:
            raise ValueError('unverified choice')
        base = self.out/(name+'.kicad_pcb')
        check(self.out,self.manifest,base.name)
        parts = build(d)
        stack = info['stack']
        dest = self.out/'designs'/(name+'-'+d.key)
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=dest.parent) as temp:
                folder = Path(temp)/'package'
                folder.mkdir()
                pcb = folder/'board.kicad_pcb'
                # KiCad regeneration can reorder the saved fill contours. Keep the
                # measured copper byte-for-byte and change only two value strings.
                code = base.read_bytes()
                original = build(Choice(**info['choice']))
                for ref in (() if d.integrated else ('R4','C10')):
                    anchor = f'(property "Reference" "{ref}"'.encode()
                    old = f'(property "Value" "{original[ref]["value"]}"'.encode()
                    new = f'(property "Value" "{parts[ref]["value"]}"'.encode()
                    if code.count(anchor)!=1:
                        raise ValueError('missing or duplicate compensation part')
                    start = code.index(b'(property "Value"',code.index(anchor))
                    if not code.startswith(old,start):
                        raise ValueError('unexpected compensation value')
                    code = code[:start]+new+code[start+len(old):]
                pcb.write_bytes(code)
                warnings = inspect(pcb,parts,stack)
                same_geometry(base,pcb)
                with (folder/'bom.csv').open('w',newline='',encoding='utf8') as stream:
                    w = csv.writer(stream,lineterminator='\n')
                    w.writerow(['reference','value','package','mpn'])
                    for ref,p in sorted(parts.items()):
                        w.writerow([ref,p['value'],p['package'],p['mpn']])
                write(folder/'circuit.json',dict(parts=parts,**records(parts),release=False))
                write(folder/'checks.json',dict(candidate=key,manifest=self.revision,release=False,
                      library_warnings=warnings,seconds=perf_counter()-start,
                      files={p.name:digest(p) for p in folder.iterdir() if p.suffix!='.kicad_prl'}))
                folder.rename(dest)
        report = read(dest/'checks.json')
        if (report['candidate']!=key or report['manifest']!=self.revision or
                any(digest(dest/f)!=report['files'][f] for f in ['board.kicad_pcb','bom.csv','circuit.json'])):
            raise ValueError('changed design package')
        return dict(folder=dest.relative_to(self.out).as_posix(),board='board.kicad_pcb',
                    board_sha256=report['files']['board.kicad_pcb'],bom='bom.csv',
                    library_warnings=report['library_warnings'])


def same_geometry(base,pcb):
    """Compare every electrical shape after reimport, including the stressed process."""
    for process in (Process(),scenarios()[1][0]):
        a,b = (shape_board(p,process) for p in (base,pcb))
        if (not a[0].equals(b[0]) or a[1].keys()!=b[1].keys() or
                any(not g.equals(b[1][k]) for k,g in a[1].items()) or
                a[2].keys()!=b[2].keys() or any(net!=b[2][k][0] or not g.equals(b[2][k][1])
                                                for k,(net,g) in a[2].items()) or
                sorted(a[3])!=sorted(b[3]) or not (a[4]==b[4]).all() or a[5]!=b[5]):
            raise ValueError('export changed modeled geometry')
