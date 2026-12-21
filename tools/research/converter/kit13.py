# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline packet IO. Trust the local contract and library, never packet-supplied approval."""
import hashlib
import json
from pathlib import Path
from schema13 import schema as packet_schema
from registry import VERSION,manifest,template,ROLES

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parents[2]/'docs/research/physics'
FILES = ('request','parts','applications','sources','gaps')


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def save(path,x):
    path.write_text(json.dumps(x,indent=1,allow_nan=False,ensure_ascii=False)+'\n',encoding='utf8')


def unique(pairs):
    result = dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError('duplicate JSON key')
    return result


def read(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
    digest(data)  # reject NaN, infinity, overflowing exponents
    return data


def library():
    return read(ROOT/'library13.json')


def references(lib):
    parts,apps = {},{}
    for stage,f in lib['fixtures'].items():
        mpn = f['controller']
        parts[stage] = dict(mpn=mpn,library_digest=digest(lib['components'][mpn]))
        apps[stage] = dict(controller=stage,family='buck',library_digest=f['sha256'])
    return parts,apps


def header(brief,context):
    from catalog13 import lookup
    return dict(evidence=digest(lookup(detail=True)),brief=brief,context=context,contract=digest(manifest()),catalog=digest(library()),
                response_schema=digest(packet_schema()))


def create(brief,out,context=None):
    if not isinstance(brief,str) or not brief.strip():
        raise ValueError('empty brief')
    schema = manifest()
    project = {key:None for fields in schema['context'].values() for key in fields}
    if context is not None:
        if not isinstance(context,dict) or set(context)-set(project):
            raise ValueError('context keys must come from the manifest')
        project.update(context)
    h = header(brief,project)
    lib = library()
    req = dict(schema=VERSION,id=digest(h),brief=brief,requirements={},ports={},scenarios={},
               preferences=[],assumptions=[],questions=[],search_scope='')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'project.json',h)
    save(out/'response.schema.json',packet_schema())
    save(out/'manifest.json',schema)
    save(out/'library.json',lib)
    from catalog13 import lookup
    save(out/'catalog.json',lookup(detail=True))
    for key in FILES:
        save(out/(key+'.json'),req if key=='request' else {})
    save(out/'templates.json',dict(
        port=dict(direction='',polarity='',return_ref=''),
        operating_profile=[dict(fraction=None,power_W=None)],
        scenario=dict(input='',output='',vin_V=None,vout_V=None,power_W=None),
        requirement=dict(quote='',value=None),
        parts={r:dict(manufacturer='',mpn='',package='',roles=[r],facts=template(['*',r])) for r in ROLES},
        application=dict(controller='',family='',companions=[],features=[],facts=template(['application'])),
        conditional={k:template([k]) for k in schema['features']},
        source={k:'' for k in schema['records']['source']},
        gap=dict(owner='research',reason='',searched=[],field='',subject=''),
        scalar=dict(state='published',value=None,unit='',grade='',conditions='',source='',locator=''),
        table=dict(state='digitized',columns=[],rows=[],conditions='',uncertainty='',method='',
                   grade='characterization',source='',locator='')))
    example = control(digest(header(CONTROL,{k:None for k in project})),lib)
    save(out/'example.json',example)
    guide = (DOCS/'converter-research-request.md').read_text(encoding='utf8')
    guide = guide[:guide.index('## One submission')]+guide[guide.index('## Human intent'):]
    guide += '\n## Complete machine field list\n\n'
    guide += '\n'.join('- '+s for s in schema['rules'])+'\n\n'
    guide += '|Field|Applies to|Type and units or columns|Affects|\n|---|---|---|---|\n'
    for key,f in schema['fields'].items():
        fmt = ', '.join(f.get('columns',[])) or f['unit'] or f['type']
        guide += f"|{key}|{', '.join(f['roles'])}|{fmt}|{f['affects']}|\n"
    (out/'ASSIGNMENT.md').write_text(
        '# Complete this packet offline\n\nRead project.json, manifest.json and library.json first. '
        'See response.schema.json for the wire format. Copy applicable templates into the five response files. Use the exact field names in '
        'manifest.json and include all inherited fields. Preserve request.id and brief. '
        'Optional catalog.json has research leads, limits and exact packet snippets. Recheck sources or supply your own evidence. Merge only chosen packet entries into parts and applications. Vendor records never set board constraints. example.json shows how to reference frozen fixtures only. Never run submitted code. '
        'Use python converter.py check JOB for all diagnostics.\n\n'+guide,encoding='utf8')
    return dict(id=req['id'],fields=len(schema['fields']),fixtures=list(lib['fixtures']))


CONTROL = 'Design a single nonisolated synchronous buck converter for 11–15 V in and 3.32 V out at 5 W.'


def control(identifier,lib):
    parts,apps = references(lib)
    quotes = dict(topology='single nonisolated synchronous buck',vin_V='11–15 V',vout_nominal_V='3.32 V',power_out_W='5 W')
    req = dict(schema=VERSION,id=identifier,brief=CONTROL,
               requirements={k:dict(value=v,quote=quotes[k]) for k,v in lib['domain'].items()},
               ports={k:dict(direction=k,polarity='positive',return_ref='GND') for k in ('input','output')},
               scenarios={str(v):dict(input='input',output='output',vin_V=v,vout_V=3.32,power_W=5)
                          for v in lib['line_V']},
               preferences=[],assumptions=['M12 full load at 25 C'],questions=[],
               search_scope='Both existing research models only')
    return dict(request=req,parts=parts,applications=apps,sources={},gaps={})
