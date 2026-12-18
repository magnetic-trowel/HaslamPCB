# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a single research kit, validate a reply, or run converter applications."""
import argparse
import json
from pathlib import Path
from kit13 import create,read,save,CONTROL,control,library
from validate13 import inspect_job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    search = commands.add_parser('lookup')
    search.add_argument('term',nargs='?',default='')
    search.add_argument('--detail',action='store_true')
    request = commands.add_parser('request')
    request.add_argument('brief',type=Path,help='verbatim UTF-8 brief')
    request.add_argument('--out',required=True,type=Path)
    request.add_argument('--context',type=Path)
    commands.add_parser('demo').add_argument('job',type=Path)
    for action in ('check','status','solve'):
        p = commands.add_parser(action)
        p.add_argument('job',type=Path)
        p.add_argument('--packet',type=Path,help='single combined reply instead of five sections')
        if action=='solve':
            p.add_argument('--out',required=True,type=Path)
            mode = p.add_mutually_exclusive_group()
            mode.add_argument('--single',action='store_true',help='M14 fixed-layout regression')
            mode.add_argument('--layouts',type=int,default=40,help='target distinct layouts (default 40)')
            p.add_argument('--widths',nargs='+',type=float,help='preferred trace widths in mm')
            p.add_argument('--pours',choices=('auto','on','off'),default='auto')
            p.add_argument('--workers',type=int,default=3)
            p.add_argument('--seed',type=int,default=2148800)
    a = parser.parse_args()
    rc = 0
    try:
        if a.command=='lookup':
            from catalog13 import lookup
            result = lookup(a.term,a.detail)
        elif a.command=='request':
            result = create(a.brief.read_text(encoding='utf-8-sig'),a.out,read(a.context) if a.context else None)
        elif a.command=='demo':
            result = create(CONTROL,a.job)
            for k,v in control(result['id'],library()).items():
                save(a.job/(k+'.json'),v)
        else:
            result,data = inspect_job(a.job,a.packet)
            if result['status']!='research_ready':
                rc = 2 if result['issues'] else 3
            elif a.command=='solve':
                if a.single and (a.widths or a.pours!='auto'):
                    raise ValueError('fixed reference cannot override routing')
                if data['request']['requirements']['topology']['value'] in ('boost','buck_boost','auto'):
                    if a.single:
                        raise ValueError('--single is the M14 buck regression only')
                    from stage15 import request_spec
                    from pipeline15b import search
                    r = data['request']
                    result = search(request_spec(r),a.out,a.layouts,a.workers,a.seed,eligible=result['eligible'],
                                    extra_lines=[x['vin_V'] for x in r['scenarios'].values()],
                                    packet=dict(report=result,data=data),widths=a.widths,pours=a.pours)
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
