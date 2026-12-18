# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent controls. Run in a dedicated interpreter because the audit hook persists."""
from pathlib import Path
import sys
from time import perf_counter
from kit13 import CONTROL,control,create,save,read,digest,library,ROOT
from registry import template
from validate13 import inspect_job


def mixed(identifier):
    reply = control(identifier,library())
    facts = template(['*','regulator'])
    for field in facts:
        facts[field]['gap'] = 'missing_'+field
        reply['gaps']['missing_'+field] = dict(subject='trial',field=field,owner='research',
            reason='Deliberately incomplete test record',searched=[])
    reply['parts']['trial'] = dict(manufacturer='Fixture',mpn='UNMODELED-TEST',
                                 package='unknown',roles=['regulator'],facts=facts)
    return reply


def require(condition,message):
    if not condition:
        raise AssertionError(message)


def audit(out):
    out.mkdir(parents=True,exist_ok=False)
    job = out/'job'
    project = create(CONTROL,job)
    packet = mixed(project['id'])
    for k,v in packet.items():
        save(job/(k+'.json'),v)
    from replay13 import execute
    seen,forbidden = set(),[]
    accessed = set()
    tracking = False
    def guard(event,args):
        if tracking and event=='open' and isinstance(args[0],str):
            path = Path(args[0])
            if path.suffix.lower() in ('.json','.csv','.kicad_pcb','.npz','.npy','.toml','.yaml','.txt'):
                if path.is_relative_to(ROOT.parents[2]) or not path.is_absolute():
                    accessed.add(path.name)
        if event in ('socket.connect','socket.getaddrinfo','socket.sendto','builtins.input','os.system'):
            forbidden.append(event)
            raise RuntimeError(event)
        if event=='subprocess.Popen':
            command = args[1]
            exe = args[0] or (command.split('"')[1] if command.startswith('"') else command.split()[0])
            name = Path(exe).stem.lower()
            seen.add(name)
            if name!='kicad-cli':
                forbidden.append(name)
                raise RuntimeError('unexpected child '+name)
    # Import numerical libraries first. Block any new interaction throughout
    # validation, both simulations, and the independent stock control.
    import fresh12
    from verify12 import verify
    from auditstress11 import reference
    from catalog9b import Choice
    from run12 import same_geometry
    sys.addaudithook(guard)
    sys.stdin.close()
    runs = []
    tracking = True
    for tag in ('first','second'):
        t = perf_counter()
        report,data = inspect_job(job)
        require(report['eligible']==['discrete','integrated'] and report['gaps'],'wrong coverage')
        result = execute(job,data,report,out/tag)
        runs.append((result,perf_counter()-t))
    tracking = False
    permitted = {f.name for f in job.glob('*.json')} | {'discrete.json','integrated.json',
        'discrete.kicad_pcb','integrated.kicad_pcb','report.json','library13.json','catalog13.json','reviews13.json','drc.json'}
    permitted.update('evidence15-'+family+suffix+'.json' for family in ('boost','bridge','buck')
                     for suffix in ('','-gaps'))
    require(not accessed-permitted,'unexpected data read '+str(accessed-permitted))
    require(runs[0][0]==runs[1][0],'nonrepeatable report, evidence or results')
    expected = read(job/'manifest.json')['inputs']
    declared = {scope+'.'+k for scope,v in expected.items() for k in v}
    optional = {'request.current_out_A','request.controller'}
    require(set(runs[0][0]['reads'])==declared-optional,
            'unknown or unexercised adapter fields')
    # Rebuild from the original M12 worker and challenge file, independently
    # of the submitted component/geometry records and decoded operating cards.
    baseline = out/'baseline'
    baseline.mkdir()
    cache = baseline/'cache'
    cache.mkdir()
    summary = {}
    for stage in ('discrete','integrated'):
        start = perf_counter()
        n = fresh12.worker((baseline,stage,5,124000),cache_dir=cache)
        require(n is not None,'failed M12 reference')
        ref = verify((baseline,n))[1]
        actual = read(out/'first'/(stage+'.json'))
        require(actual['routes']==read(baseline/(n+'.routes')),'route mismatch')
        same_geometry(baseline/(n+'.kicad_pcb'),out/'first'/(stage+'.kicad_pcb'))
        require(actual['rows']==read(out/'second'/(stage+'.json'))['rows'],'row replay mismatch')
        d = Choice(**read(baseline/(n+'.json'))['choice'])
        errors = {}
        for q in fresh12.options(d):
            a,x = reference(actual['rows'],q)
            b,y = reference(ref['rows'],q)
            require(len(x)==30 and x.keys()==y.keys() and a['reasons']==b['reasons'],'coverage mismatch')
            require(a['metrics']==actual['results'][q.key]['metrics'],'envelope mismatch')
            for marker in x:
                for axis,value in x[marker].items():
                    other = y[marker][axis]
                    if value is None or other is None:
                        require(value==other,'different observable')
                    else:
                        errors[axis] = max(errors.get(axis,0.),abs(value-other))
        require(max(errors.values())<1e-11,'different metrics '+str(errors))
        summary[stage] = dict(reference_s=perf_counter()-start,networks=len(actual['results']),
                             operating_points=len(actual['rows']),max_error=errors,
                             same_geometry=True,same_routes=True)
    require(not forbidden,'unexpected external interaction')
    evidence = dict(model=library()['model_revision'],packet=digest(packet),manifest=project['id'],
        reads=runs[0][0]['reads'],repeat_s=[t for _,t in runs],same_report=True,controls=summary,
        project_data=sorted(accessed),child_tools=sorted(seen),blocked_attempts=forbidden,unreviewed_excluded='trial',
        reported_gaps=len(report['gaps']),release=False)
    save(out/'audit.json',evidence)
    print(summary)


if __name__=='__main__':
    audit(Path(sys.argv[1]))
