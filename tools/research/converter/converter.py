# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a single research kit, validate a reply, or run converter applications."""
import argparse
import json
from pathlib import Path
from kit13 import create,read,save,CONTROL,control,library
from validate13 import inspect_job


def selection_count(value):
    if value in ('front','all'):
        return value
    count = int(value)
    if count<=0:
        raise ValueError('expected positive count')
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    automatic = commands.add_parser('synthesize',help='M18c automatic converter research from a load profile')
    automatic.add_argument('profile',type=Path)
    automatic.add_argument('--compete',action='store_true',help='M18f preset 1.80 V or M18e controller and magnetic competition with SPICE replay')
    automatic.add_argument('--adjustable',action='store_true',help='use M18e adjustable-divider competition')
    automatic.add_argument('--out',required=True,type=Path)
    automatic.add_argument('--seed',required=True,type=int)
    automatic.add_argument('--layouts',type=int,default=32)
    automatic.add_argument('--workers',type=int,default=2)
    cell = commands.add_parser('cell-buck',help='nonisolated TPS62260 research from a current profile')
    cell.add_argument('profile',type=Path)
    cell.add_argument('--out',required=True,type=Path)
    cell.add_argument('--seed',required=True,type=int)
    cell.add_argument('--layouts',type=int,default=32)
    cell.add_argument('--workers',type=int,default=2)
    choices = commands.add_parser('alternatives',help='read a completed joint search')
    choices.add_argument('out',type=Path)
    choices.add_argument('selection',nargs='?',default='front',help='positive count, front or all')
    search = commands.add_parser('lookup')
    search.add_argument('term',nargs='?',default='')
    search.add_argument('--detail',action='store_true')
    request = commands.add_parser('request')
    request.add_argument('--provider',choices=('standard','flyback','LT1615','LT8302'),default='standard')
    request.add_argument('brief',type=Path,help='verbatim UTF-8 brief')
    request.add_argument('--out',required=True,type=Path)
    request.add_argument('--context',type=Path)
    demonstration = commands.add_parser('demo')
    demonstration.add_argument('job',type=Path)
    demonstration.add_argument('--provider',choices=('standard','flyback','LT1615','LT8302'),default='standard')
    for action in ('check','status','solve'):
        p = commands.add_parser(action)
        p.add_argument('job',type=Path)
        p.add_argument('--packet',type=Path,help='single combined reply instead of five sections')
        if action=='solve':
            p.add_argument('--out',required=True,type=Path)
            mode = p.add_mutually_exclusive_group()
            mode.add_argument('--single',action='store_true',help='M14 fixed-layout regression')
            mode.add_argument('--layouts',type=int,default=40,help='target distinct layouts (default 40)')
            p.add_argument('--joint',action='store_true',help='joint package search, layouts bounds route attempts')
            p.add_argument('--loaded-axes',nargs='+',choices=['harmonics_V','magnetic_V','electric_V','copper_mm2','drills','drill_tools','copper_mm3','fabrication_cost','input_harmonics_A','victim_harmonics_V'],
                           help='add host objectives and use iterative copper refinement with --power-refine')
            p.add_argument('--shared-hybrid',action='store_true',help='cooperate on a single archive with diverse roots and launch relocation')
            p.add_argument('--adaptive-hybrid',action='store_true',help='search frontier gaps and redundant copper with adaptive stopping')
            p.add_argument('--hybrid',action='store_true',help='fit host starts and schedule specialist edits')
            p.add_argument('--refine-seconds',type=float,help='wall time per host after initial screens with --hybrid')
            p.add_argument('--power-refine',type=int,default=0,help='loaded copper trials per host')
            p.add_argument('--library-size',type=lambda v:'auto' if v=='auto' else int(v),help='auto or number of native implementations for portfolio host attachment')
            p.add_argument('--host',type=Path,help='host geometry request, automatically runs attached module search')
            p.add_argument('--sites',type=Path,help='host site list for modules evaluation')
            p.add_argument('--evaluation',choices=('legacy','starts','adaptive','hybrid','modules','unified','adaptive_host','fusion','portfolio'),default='legacy',
                           help='packaged joint search policy, starts and adaptive use --relax 9')
            p.add_argument('--relax',type=int,choices=(1,2,3,4,5,6,7,8,9,10),help='field-guided portfolio revision (10 adds network descent and adaptive islands)')
            p.add_argument('--settle',action='store_true',help='evolve connected neighborhoods in every portfolio batch')
            p.add_argument('--portfolio',action='store_true',help='M16e shared archive and adaptive routing strategies')
            p.add_argument('--improve',action='store_true',help='M16d local evolution for packaged joint searches')
            p.add_argument('--protect-net',action='append',default=[],help='exclude net from local geometry edits')
            p.add_argument('--axes',nargs='+',help='ordered objective keys for --joint')
            p.add_argument('--alternatives',help='positive count, front or all for --joint')
            p.add_argument('--quotes',type=Path,help='assembly prices by model hash and stack for --joint')
            p.add_argument('--widths',nargs='+',type=float,help='preferred trace widths in mm')
            p.add_argument('--pours',choices=('auto','on','off'),default='auto')
            p.add_argument('--workers',type=int,default=3)
            p.add_argument('--seed',type=int,default=2148800)
    a = parser.parse_args()
    rc = 0
    try:
        if a.command=='synthesize':
            profile = read(a.profile)
            if a.adjustable:
                from compete18d import run
            elif isinstance(profile,dict) and profile.get('vout_V')==1.8 and profile.get('isolated') is False and (
                    a.compete or 'battery' in profile):
                from provider18f import run
            elif a.compete or (isinstance(profile,dict) and profile.get('isolated') is True):
                from compete18d import run
            else:
                from run18c import run
            result = run(profile,a.out,a.layouts,a.workers,a.seed)
            if result['status']!='research':
                rc = 3
        elif a.command=='alternatives' and (a.out/'preset-profile.json').exists():
            from provider18f import choices
            result = choices(a.out,selection_count(a.selection))
        elif a.command=='alternatives' and (a.out/'competition-profile.json').exists():
            from compete18d import choices
            result = choices(a.out,selection_count(a.selection))
        elif a.command=='alternatives' and (a.out/'research.json').exists():
            from run18c import alternatives
            result = alternatives(a.out,selection_count(a.selection))
        elif a.command=='cell-buck':
            from cell18b import from_current,search as run_cell,timed
            spec = from_current(read(a.profile))
            result,clock = timed(lambda:run_cell(a.out,spec,a.layouts,a.workers,a.seed))
            save(a.out/'clock.json',clock)
            ledger = read(a.out/'ledger.json')
            if result['front']:
                best = ledger[result['front'][0]]
                result.update(board=best['board'],metrics=best['metrics'],divider_ohm=[best['top_ohm'],180000],
                              closest_voltage=ledger[result['lowest_error']]['board'])
            else:
                rc = 3
        elif a.command=='alternatives':
            campaign = read(a.out/'joint.json')
            if campaign.get('provider')=='flyback18':
                from provider18 import response
            elif campaign.get('provider')=='buck16b':
                from buck16b import response
            else:
                from joint16 import response
            result = response(a.out,campaign,selection_count(a.selection))
        elif a.command=='lookup':
            from catalog13 import lookup
            result = lookup(a.term,a.detail)
            if a.term:
                from partlib import records
                result['research_only'] = [x if a.detail else dict(mpn=x['mpn'],manufacturer=x['manufacturer'],
                        stock=x.get('stock',[]),status=x['status'])
                    for x in records().values() if a.term.casefold() in x['mpn'].casefold()]
        elif a.command in ('request','demo') and a.provider!='standard':
            import provider18
            if getattr(a,'context',None):
                raise ValueError('supply isolation constraints in flyback.json')
            part = None if a.provider=='flyback' else a.provider
            if a.command=='request':
                result = provider18.create(a.brief.read_text(encoding='utf-8-sig'),a.out,part=part)
            elif part=='LT1615':
                result = provider18.create('Isolated flyback 2–4.3 V DC to 1.81 V, 50 mA rated. '
                    '5 mA 80%, 25 mA 15%, 50 mA 5%. 4 mm gap at 25 C.',a.job,demo=True,part=part)
            else:
                result = provider18.create('Isolated flyback 18–30 V DC to 5 V at 5 W. '
                    '95% at 0.1 W, 5% rated. 4 mm research corridor at 25 C.',a.job,demo=True,part=part)
        elif a.command=='request':
            result = create(a.brief.read_text(encoding='utf-8-sig'),a.out,read(a.context) if a.context else None)
        elif a.command=='demo':
            result = create(CONTROL,a.job)
            for k,v in control(result['id'],library()).items():
                save(a.job/(k+'.json'),v)
        elif (a.job/'flyback-project.json').exists():
            import provider18
            result,job,options = provider18.inspect(a.job,a.packet)
            if result['status']!='research_ready':
                rc = 2 if result['issues'] else 3
            elif a.command=='solve':
                if (a.single or a.host or a.sites or a.loaded_axes or a.power_refine or a.quotes
                    or a.library_size is not None or a.hybrid or a.adaptive_hybrid or a.shared_hybrid
                    or a.refine_seconds is not None or a.improve or a.protect_net or a.portfolio or a.settle
                    or a.evaluation!='legacy' or a.relax or a.pours!='auto'):
                    raise ValueError('flyback supports layouts, workers, seed, axes, widths and alternatives only')
                count = selection_count(a.alternatives or '1')
                archive = provider18.search(a.out,job,options,budget=a.layouts,seed=a.seed,
                                            workers=a.workers,widths=a.widths,axes=a.axes)
                result = provider18.response(a.out,archive,count)
        else:
            result,data = inspect_job(a.job,a.packet)
            if result['status']!='research_ready':
                rc = 2 if result['issues'] else 3
            elif a.command=='solve':
                if 'operating_profile' in data['request']:
                    a.joint = True
                a.hybrid = a.hybrid or a.adaptive_hybrid or a.shared_hybrid
                if a.hybrid and not a.power_refine or a.refine_seconds is not None and not a.hybrid:
                    raise ValueError('--hybrid requires --power-refine and owns --refine-seconds')
                if a.loaded_axes and (not a.host or a.evaluation!='portfolio'):
                    raise ValueError('--loaded-axes requires --host --evaluation portfolio')
                if a.power_refine<0 or a.power_refine and (not a.host or a.evaluation!='portfolio'):
                    raise ValueError('--power-refine needs a nonnegative budget with --host --evaluation portfolio')
                if a.library_size is not None and (not a.host or a.evaluation!='portfolio' or a.library_size!='auto' and a.library_size<1):
                    raise ValueError('--library-size needs a positive size with --host --evaluation portfolio')
                if a.host:
                    if a.sites or a.single or a.axes or a.evaluation not in ('legacy','unified','adaptive_host','fusion','portfolio'):
                        raise ValueError('--host owns the interface bank, physical axes and policy')
                    from attach16r import prepare,attach
                    request = read(a.host)
                    host_sites,_ = prepare(request)
                    # Keep M16o.5 for overall frontier volume. Coverage-first search is opt-in.
                    if a.evaluation in ('unified','adaptive_host','fusion','portfolio'):
                        a.joint,a.relax = True,10
                    else:
                        a.evaluation,a.joint,a.relax = 'modules',True,8
                    a.layouts = max(a.layouts,len(host_sites))
                if not a.host and a.evaluation in ('unified','adaptive_host','fusion','portfolio'):
                    raise ValueError('host optimization requires --host')
                if not a.host and (a.sites is not None)!=(a.evaluation=='modules'):
                    raise ValueError('--sites and --evaluation modules must be supplied together')
                if a.evaluation!='legacy' and (not a.joint or not a.relax):
                    raise ValueError('--evaluation requires --joint and --relax')
                a.settle = a.settle or bool(a.relax)
                a.portfolio = a.portfolio or a.settle
                a.improve = a.improve or a.portfolio
                if a.protect_net and not a.improve:
                    raise ValueError('--protect-net requires --improve')
                if a.improve and (not a.joint or data['request']['requirements']['topology']['value'] not in ('boost','buck_boost','auto')):
                    raise ValueError('--improve requires a packaged joint search')
                if not a.joint and (a.axes or a.alternatives or a.quotes):
                    raise ValueError('joint search options require --joint')
                if a.joint and a.single:
                    raise ValueError('joint and fixed layout are mutually exclusive')
                if a.single and (a.widths or a.pours!='auto'):
                    raise ValueError('fixed reference cannot override routing')
                if data['request']['requirements']['topology']['value'] in ('boost','buck_boost','auto'):
                    if a.single:
                        raise ValueError('--single is the M14 buck regression only')
                    from stage15 import request_spec
                    r = data['request']
                    options = dict(eligible=result['eligible'],extra_lines=[x['vin_V'] for x in r['scenarios'].values()],
                                   packet=dict(report=result,data=data),widths=a.widths,pours=a.pours)
                    if a.joint:
                        from joint16 import search,response
                        count = selection_count(a.alternatives or '1')
                        campaign = search(request_spec(r),a.out,budget=a.layouts,workers=a.workers,seed=a.seed,
                                          axes=a.axes or None,improve=a.improve,portfolio=a.portfolio,settle=a.settle,relax=a.relax or 0,evaluation=a.evaluation,sites=host_sites if a.host else read(a.sites) if a.sites else None,protected=a.protect_net,quotes=read(a.quotes) if a.quotes else None,**options)
                        result = attach(a.out,request,selection=count,limit=a.library_size,refine=a.power_refine,extra=a.loaded_axes or (),hybrid=a.hybrid,seconds=a.refine_seconds,adaptive=a.adaptive_hybrid,shared=a.shared_hybrid) if a.host else response(a.out,campaign,count)
                    else:
                        from pipeline15b import search
                        result = search(request_spec(r),a.out,a.layouts,a.workers,a.seed,**options)
                elif a.joint:
                    from buck16b import search,response
                    count = selection_count(a.alternatives or '1')
                    campaign = search(a.job,a.out,a.packet,budget=a.layouts,workers=a.workers,seed=a.seed,
                                      widths=a.widths,pours=a.pours,axes=a.axes,
                                      quotes=read(a.quotes) if a.quotes else None)
                    result = response(a.out,campaign,count)
                elif a.single:
                    from replay13 import execute
                    result = execute(a.job,data,result,a.out)
                else:
                    from search14 import search
                    result = search(a.job,a.out,a.packet,target=a.layouts,workers=a.workers,seed=a.seed,
                                    widths=a.widths,pours=a.pours)
            if a.command=='status':
                result = dict(result,issues=len(result['issues']),gaps=len(result['gaps']))
    except (ValueError,OSError,RuntimeError,ArithmeticError,MemoryError) as exc:
        result,rc = dict(status='error',reason=str(exc),release=False),1
    print(json.dumps(result,indent=2,allow_nan=False))
    return rc


if __name__=='__main__':
    raise SystemExit(main())
