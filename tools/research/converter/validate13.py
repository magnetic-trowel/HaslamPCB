# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate untrusted, data-only submissions offline. No submitted paths are opened."""
from datetime import date
from math import isclose,isfinite
import sys
import re
from kit13 import FILES,ROOT,read,digest,library,header
from registry import (VERSION,RECORDS,STATES,UNITS,OWNERS,GRADES,FAMILIES,FEATURES,ROLES,
                      applicable,manifest)

sys.path.insert(0,str(ROOT.parent/'buck'))
from brief12 import conflicts


def text(x):
    return isinstance(x,str) and bool(x.strip())


def number(x):
    return type(x) in (float,int) and abs(x)<1e308 and isfinite(x)


def names(x):
    return isinstance(x,list) and all(map(text,x)) and len(x)==len(set(x))


def record(x):
    return x if isinstance(x,dict) else {}


def supported_quote(key,value,quote):
    if key=='topology' and value=='buck':
        return bool(re.search(r'\bbuck\b(?![- ]?boost)|step[- ]down',quote,re.I))
    if key=='topology' and value=='auto':
        return bool(re.search(r'\b(?:auto(?:matic)?|any topology|choose (?:the )?topology)\b',quote,re.I))
    if key=='topology' and value in ('boost','buck_boost'):
        is_bridge = bool(re.search(r'\bbuck[- ]?boost\b',quote,re.I))
        return is_bridge if value=='buck_boost' else not is_bridge and bool(re.search(r'\bboost\b|step[- ]up',quote,re.I))
    if key=='controller':
        return value.casefold() in quote.casefold()
    if key=='topology' and value=='single_nonisolated_synchronous_buck':
        return all(re.search(pattern,quote,re.I) for pattern in
                   (r'\bbuck\b(?![- ]?boost)|step[- ]down',r'(?<!non-)(?<!non )(?<!not )\bsync(?:hronous)?\b',r'\bnon[- ]?isolated\b'))
    if key not in UNITS:
        return True
    unit = '°?C' if key=='max_C' else UNITS[key]
    quote = quote.replace('\u2212','-')
    if re.search(r'\u00b1|\d,\d{3}\b|\d\s*M[VAW]\b',quote):
        return False
    quantity = r'(?<![\d.,+])([+-]?(?:\d+(?:\.\d+)?|\.\d+))'
    if key=='vin_V':
        rows = re.findall(quantity+r'\s*(m?V)?\s*(?:[-–—]|to)\s*'+quantity+r'\s*(m?V)\b',quote,re.I)
        rows.extend((lo,u,hi,v) for hi,v,lo,u in re.findall(quantity+r'\s*(m?V)\s+down to\s+'+quantity+r'\s*(m?V)\b',quote,re.I))
        if not rows and value[0]==value[1] and re.search(r'\b(?:vin|input|in)\b',quote,re.I):
            return supported_quote('vout_nominal_V',value[0],quote)
        return any(isclose(float(lo)*(.001 if (u or v).startswith('m') else 1),value[0]) and
                   isclose(float(hi)*(.001 if v.startswith('m') else 1),value[1]) for lo,u,hi,v in rows)
    quantity = r'(?<![-\d.,+])([+-]?(?:\d+(?:\.\d+)?|\.\d+))'
    return any(isclose(float(n)*(.001 if prefix=='m' else 1),value)
               for n,prefix in re.findall(quantity+r'\s*(m?)'+unit+r'\b',quote,re.I))


class Check:
    def __init__(self):
        self.issues = []
        self.pending = []

    def issue(self,path,reason,owner='research',affects='submission'):
        self.issues.append(dict(path=path,reason=reason,owner=owner,affects=affects))

    def fields(self,path,row,kind,optional=()):
        required = RECORDS[kind]
        if not isinstance(row,dict):
            self.issue(path,'expected object')
        row = record(row)
        for k in required:
            if k not in row:
                self.issue(path+'.'+k,'missing')
        for k in sorted(set(row)-set(required)-set(optional)):
            self.issue(path+'.'+k,'unexpected field')
        return row

    def intent(self,r,project):
        r = self.fields('request',r,'request',('operating_profile','profile_models'))
        for key,value in (('id',digest(project)),('brief',project['brief']),('schema',VERSION)):
            if r.get(key)!=value:
                self.issue('request.'+key,'does not match generated project')
        for scope in ('requirements','ports','scenarios'):
            if not isinstance(r.get(scope),dict) or not all(map(text,record(r.get(scope)))):
                self.issue('request.'+scope,'expected records with nonempty IDs')
        for k in ('preferences','assumptions','questions'):
            if not names(r.get(k)):
                self.issue('request.'+k,'expected list of distinct strings')
        if not text(r.get('search_scope')):
            self.issue('request.search_scope','state search scope and exclusions')
        req = {}
        for k,item in record(r.get('requirements')).items():
            p = 'request.requirements.'+k
            item = record(item)
            q,v = item.get('quote'),item.get('value')
            if not text(q) or q not in project['brief']:
                self.issue(p+'.quote','cite exact brief text')
            elif k in UNITS and not any(match.start()==0 or
                    project['brief'][match.start()-1] not in '0123456789.,+-\u2212\u00b1'
                    for match in re.finditer(re.escape(q),project['brief'])):
                self.issue(p+'.quote','include sign and complete number')
            if set(item)-{'value','quote','unit'} or item.get('unit',UNITS.get(k))!=UNITS.get(k):
                self.issue(p,'unexpected field or wrong unit')
            if k=='vin_V':
                ok = isinstance(v,list) and len(v)==2 and all(map(number,v)) and 0<v[0]<=v[1]
            elif k in UNITS:
                ok = number(v) and (k=='max_C' or (v!=0 if k=='vout_nominal_V' else v>=0))
            else:
                ok = k in ('topology','controller','other') and text(v)
            if ok:
                if text(q) and not supported_quote(k,v,q):
                    self.issue(p+'.quote','quoted clause does not support this value')
                req[k] = v
            else:
                self.issue(p,'invalid requirement, preserve unsupported conditions in other')
        for k in ('vin_V','vout_nominal_V'):
            if k not in req:
                self.issue('request.requirements.'+k,'missing operating envelope','human')
        if not {'current_out_A','power_out_W'} & req.keys():
            self.issue('request.requirements','need output current or power','human')
        if {'vout_nominal_V','current_out_A','power_out_W'}<=req.keys():
            if not isclose(abs(req['vout_nominal_V'])*req['current_out_A'],req['power_out_W']):
                self.issue('request.requirements','inconsistent simultaneous V, I and P')
        brief = project['brief']
        if re.search(r'\bboth\s+[\d.]+\s*m?V\s+and\s+[\d.]+\s*m?V\s+simultaneously',brief,re.I):
            self.issue('request.requirements.vout_nominal_V','conflicting simultaneous output voltages','human')
        explicit = re.findall(r'\b(?:idle|run) at ([\d.]+)\s*(m?)W(?: output)? for ([\d.]+)%',brief,re.I)
        if explicit and 'operating_profile' not in r:
            self.issue('request.operating_profile','load fractions in brief require a profile')
        if 'vin_V' in req:
            if 'operating_profile' in r:
                from profile17b import check
                vo = req.get('vout_nominal_V',0)
                try:
                    profile = check(r['operating_profile'],req['vin_V'],req.get('power_out_W',vo*req.get('current_out_A',0)))
                    for n,u,pct in explicit:
                        power = float(n)*(.001 if u=='m' else 1)
                        if not isclose(sum(x['fraction'] for x in profile if isclose(x['power_W'],power)),float(pct)/100):
                            self.issue('request.operating_profile','state power or time fraction contradicts brief')
                    for x in profile:
                        if not any(number(c.get('vin_V')) and x.get('vin_V',c['vin_V'])==c['vin_V']
                                   and isclose(x['power_W'],c.get('power_W',vo*c.get('current_A',0)))
                                   for c in record(r.get('scenarios')).values() if isinstance(c,dict)):
                            self.issue('request.operating_profile','state needs a matching scenario')
                    brief = re.sub(r'\bidle at (\d+(?:\.\d+)?)\s*(m?)W output\b',
                        lambda m:'' if any(isclose(float(m[1])*(.001 if m[2]=='m' else 1),x['power_W'])
                                          for x in profile) else m[0],brief,flags=re.I)
                except (ValueError,TypeError) as exc:
                    self.issue('request.operating_profile',str(exc))
            for k in conflicts(brief,req):
                self.issue('request.requirements.'+k,'reconcile with original wording')
        ports = record(r.get('ports'))
        for name,x in ports.items():
            p = 'request.ports.'+name
            x = self.fields(p,x,'port')
            if x.get('direction') not in ('input','output') or x.get('polarity') not in ('positive','negative') or not text(x.get('return_ref')):
                self.issue(p,'invalid port')
        if not ports:
            self.issue('request.ports','expected named ports')
        cases = record(r.get('scenarios'))
        if not cases:
            self.issue('request.scenarios','provide correlated operating points')
        for name,x in cases.items():
            p = 'request.scenarios.'+name
            x = self.fields(p,x,'scenario',['current_A','power_W'])
            for side,key in [('input','vin_V'),('output','vout_V')]:
                port = record(ports.get(str(x.get(side))))
                val = x.get(key)
                if port.get('direction')!=side or not number(val) or not val or (val>0)!=(port.get('polarity')=='positive'):
                    self.issue(p+'.'+key,'invalid port, voltage or polarity')
            v,i,w = (x.get(k) for k in ('vout_V','current_A','power_W'))
            if (i is None and w is None) or any(not number(t) or t<0 for t in (i,w) if t is not None):
                self.issue(p,'invalid load')
            elif number(v) and number(i) and number(w) and not isclose(abs(v)*i,w):
                self.issue(p,'inconsistent load')
            if 'vin_V' in req and number(x.get('vin_V')) and not req['vin_V'][0]<=x['vin_V']<=req['vin_V'][1]:
                self.issue(p+'.vin_V','outside requested range')
            if 'vout_nominal_V' in req and v!=req['vout_nominal_V']:
                self.issue(p+'.vout_V','inconsistent regulated output')
        return req

    def evidence(self,data):
        self.sources,self.gaps = data['sources'],data['gaps']
        self.used_gaps = set()
        for name,x in self.sources.items():
            p = 'sources.'+name
            x = self.fields(p,x,'source',['sha256','type','license'])
            if not all(text(x.get(k)) for k in RECORDS['source']):
                self.issue(p,'missing source metadata')
            try:
                date.fromisoformat(str(x.get('retrieved')))
            except ValueError:
                self.issue(p+'.retrieved','expected ISO date')
            if not str(x.get('url')).startswith(('https://','http://')):
                self.issue(p+'.url','expected document URL')
            if 'sha256' in x and not valid_hash(x['sha256']):
                self.issue(p+'.sha256','invalid digest')
        for name,x in self.gaps.items():
            p = 'gaps.'+name
            x = self.fields(p,x,'gap')
            if x.get('owner') not in OWNERS or not all(text(x.get(k)) for k in ('reason','subject','field')):
                self.issue(p,'invalid owner, reason or affected field')
            if not names(x.get('searched')) or set(x['searched'])-self.sources.keys():
                self.issue(p+'.searched','expected known source IDs')

    def facts(self,path,name,row,roles):
        expected = applicable(roles)
        facts = record(row.get('facts'))
        for k in sorted(facts.keys()-expected.keys()):
            self.issue(path+'.facts.'+k,'unknown or inapplicable field')
        for k,spec in expected.items():
            p = path+'.facts.'+k
            f = record(facts.get(k))
            state = f.get('state')
            def bad(message):
                self.issue(p,message,spec['owner'],spec['affects'])
            if state not in STATES:
                bad('supply evidence or explicit gap')
                continue
            if state in ('unavailable','conflict'):
                gap = record(self.gaps.get(str(f.get('gap'))))
                self.used_gaps.add(str(f.get('gap')))
                if gap.get('subject')!=name or gap.get('field')!=k or set(f)!={'state','gap'}:
                    bad('reference matching gap')
                else:
                    self.pending.append(dict(path=p,owner=gap.get('owner'),affects=spec['affects'],
                                             reason=gap.get('reason'),state=state))
                continue
            if state=='not_applicable':
                if not text(f.get('reason')) or set(f)!={'state','reason'}:
                    bad('explain inapplicability')
                continue
            extras = ['min','typ','max','uncertainty','method','original','dependencies','tolerance']
            extras += ['columns','rows'] if spec['type']=='table' else ['value','unit']
            self.fields(p,f,'fact',extras)
            if not text(f.get('source')) or f['source'] not in self.sources or not text(f.get('locator')):
                bad('unknown source or missing page/figure')
            if f.get('grade') not in spec['grades'] or not (text(f.get('conditions')) or record(f.get('conditions'))):
                bad('grade and test conditions required')
            if spec['type']=='number':
                bounds = [f[t] for t in ('min','typ','max') if t in f]
                if not number(f.get('value')) or f.get('unit')!=spec['unit']:
                    bad('expected finite value in '+spec['unit'])
                if (not all(map(number,bounds)) or sorted(bounds)!=bounds or
                    (number(f.get('value')) and not f.get('min',f['value'])<=f['value']<=f.get('max',f['value']))):
                    bad('invalid bounds')
            elif spec['type']=='text':
                if not text(f.get('value')):
                    bad('expected text')
            else:
                rows,columns = f.get('rows'),spec['columns']
                if f.get('columns')!=columns or not isinstance(rows,list) or not rows or any(
                        not isinstance(r,list) or len(r)!=len(columns) or not all(map(number,r)) for r in rows):
                    bad('expected finite rows in declared column order')
                if not text(f.get('method')) or not text(f.get('uncertainty')):
                    bad('give table method and uncertainty')


def valid_hash(x):
    return text(x) and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def evaluate(project,data):
    check = Check()
    lib = library()
    for key in FILES:
        if not isinstance(data.get(key),dict):
            check.issue(key,'expected object keyed by ID')
            data[key] = {}
        elif not all(map(text,data[key])):
            check.issue(key,'empty ID')
    for k in sorted(data.keys()-set(FILES)):
        check.issue(k,'unrecognized packet section')
    req = check.intent(data['request'],project)
    check.evidence(data)
    from catalog13 import selection,reviewed
    db,review = reviewed()
    selected = selection((db,review),stages=True)
    parts,apps = selected['parts'],selected['applications']
    known,available = {},{}
    for name,item in data['parts'].items():
        p = 'parts.'+name
        row = record(item)
        if 'library_digest' in row:
            if row!=parts.get(name):
                check.issue(p,'stale or unknown catalog reference')
            else:
                known[name] = row['mpn']
            continue
        row = check.fields(p,item,'part')
        if not all(text(row.get(k)) for k in ('manufacturer','mpn','package')):
            check.issue(p,'incomplete exact device identity')
        roles = row.get('roles')
        if not names(roles) or not roles or set(roles)-set(ROLES):
            check.issue(p+'.roles','unknown or empty role list')
            roles = []
        check.facts(p,name,row,['*',*roles])
        facts = record(row.get('facts'))
        for low,high in [('vin_min','vin_max'),('vout_min','vout_max'),('frequency_min','frequency_max')]:
            a,b = (record(facts.get(k)).get('value') for k in (low,high))
            if number(a) and number(b) and a>b:
                check.issue(p+'.facts.'+high,'below '+low)
    for name,item in data['applications'].items():
        p = 'applications.'+name
        row = record(item)
        if 'library_digest' in row:
            if row!=apps.get(name) or name not in known:
                check.issue(p,'stale or unbound application')
            else:
                available[name] = known[name]
            continue
        row = check.fields(p,item,'application')
        part = record(data['parts'].get(str(row.get('controller'))))
        roles = part.get('roles',[])
        if not text(row.get('controller')) or not part or not (('library_digest' in part) or
                            (names(roles) and {'controller','regulator'} & set(roles))):
            check.issue(p+'.controller','missing control device')
        companions = row.get('companions')
        if not names(companions) or set(companions)-data['parts'].keys():
            check.issue(p+'.companions','use known part IDs')
        features = row.get('features')
        if not names(features) or set(features)-set(FEATURES):
            check.issue(p+'.features','unknown feature')
            features = []
        family = row.get('family')
        if family not in FAMILIES:
            check.issue(p+'.family','use extension for an unsupported family')
        for families,feature in [(('buck_boost',),'crossing'),(('flyback','forward'),'isolated'),
                                 (('extension',),'extension')]:
            if family in families and feature not in features:
                check.issue(p+'.features','missing '+feature)
                features = [*features,feature]
        check.facts(p,name,row,['application',*features])
        check.pending.append(dict(path=p,owner='review',affects='simulation',
                                  reason='requires independent model and application onboarding'))
    for gap in sorted(check.gaps.keys()-check.used_gaps):
        check.issue('gaps.'+gap,'orphan gap, reference it from its field')
    if not data['applications']:
        check.issue('applications','no candidate applications')
    for name,part in data['parts'].items():
        if record(part).get('library_digest') is None:
            check.pending.append(dict(path='parts.'+name,owner='review',affects='simulation',
                                      reason='unreviewed component'))
    if 'controller' in req:
        available = {k:v for k,v in available.items() if v==req['controller']}
        if not any(record(p).get('mpn')==req['controller'] for p in data['parts'].values()):
            check.issue('request.requirements.controller','mandatory MPN absent from portfolio')
    blockers = []
    if set(req)-lib['domain'].keys()-{'controller','current_out_A'}:
        blockers.append('additional requirements need model support')
        if 'package' in str(req.get('other','')).lower() or 'chip carrier' in str(req.get('other','')).lower():
            blockers.append('required controller package is not qualified')
    if any(v is not None for k,v in project['context'].items() if k not in ('quantity','region','currency')):
        blockers.append('project overrides need engineering review')
    ports = record(data['request'].get('ports'))
    if (len(ports)!=2 or len({str(record(x).get('return_ref')) for x in ports.values()})!=1):
        blockers.append('model requires one input and output sharing a return')
    if data['request'].get('questions'):
        blockers.append('unresolved decisions')
    excluded = {}
    if req.get('topology')=='boost' and 'vin_V' in req and req.get('vout_nominal_V',float('inf'))<=max(req['vin_V']):
        blockers.append('boost cannot step down over the requested input range')
    stage = req.get('topology') in ('boost','buck_boost','auto')
    if not blockers and not check.issues and stage:
        from stage15 import request_spec,synthesize
        try:
            spec = request_spec(data['request'])
            lines = [x['vin_V'] for x in data['request']['scenarios'].values()]
            for name in list(available):
                try:
                    synthesize(spec,[name],lines)
                except ValueError as exc:
                    excluded[name] = str(exc)
                    del available[name]
        except ValueError as exc:
            blockers.append(str(exc))
    elif not blockers and not check.issues:
        from problem14 import Problem,plan
        try:
            problem = Problem.parse(data['request'])
        except ValueError as exc:
            blockers.append(str(exc))
        else:
            for name in list(available):
                try:
                    if name not in db['controllers']:
                        raise ValueError('requires different topology')
                    if 'operating_profile' in data['request'] and not db['controllers'][name].get('channels_mohm'):
                        raise ValueError('uncharacterized light-load switch model')
                    plan(problem,db['controllers'][name],db,lib)
                except ValueError as exc:
                    excluded[name] = str(exc)
                    del available[name]
    if 'profile_models' in data['request']:
        from profile17b import calibration
        models = data['request']['profile_models']
        try:
            if 'operating_profile' not in data['request'] or not isinstance(models,dict):
                raise ValueError('model overrides require a profile and MPN map')
            for mpn in models:
                if mpn not in known.values():
                    raise ValueError('missing reviewed controller '+mpn)
                calibration(models,mpn,buck=not stage)
        except ValueError as exc:
            check.issue('request.profile_models',str(exc))
    if not available:
        blockers.append('no compatible application')
    status = 'invalid' if check.issues else 'blocked' if blockers else 'research_ready'
    return dict(schema='haslam.converter-report/1',status=status,release=False,
                packet_sha256=digest(data),project_sha256=digest(project),issues=check.issues,
                excluded=excluded,claims=review['policy'],unresolved={k:db['controllers'][k]['unresolved'] if k in db['controllers']
                else [db['components'][v]['scope']] for k,v in available.items()},
                gaps=check.pending,blockers=blockers,scope='M15 CCM research module, no release or approved footprint' if stage else lib['scope'],
                eligible=sorted(available) if status=='research_ready' else [])


def inspect_job(folder,packet=None):
    errors = []
    def load(path):
        try:
            return read(path)
        except (OSError,ValueError,RecursionError) as exc:
            errors.append(dict(path=path.name,reason=str(exc)))
            return {}
    project = record(load(folder/'project.json'))
    if not text(project.get('brief')) or not isinstance(project.get('context'),dict) or (
            header(project.get('brief'),project.get('context'))!=project):
        errors.append(dict(path='project.json',reason='invalid project or stale version'))
    from schema13 import schema
    from catalog13 import lookup
    for name,expected in [('catalog',lookup(detail=True)),('manifest',manifest()),('library',library()),('response.schema',schema())]:
        if digest(load(folder/(name+'.json')))!=digest(expected):
            errors.append(dict(path=name+'.json',reason='changed trusted inputs'))
    data = load(packet) if packet else {k:load(folder/(k+'.json')) for k in FILES}
    if not isinstance(data,dict):
        errors.append(dict(path='packet',reason='must be an object'))
        data = {}
    result = evaluate(header(str(project.get('brief','')),record(project.get('context'))),data)
    if errors:
        result['issues'][:0] = errors
        result.update(status='invalid',eligible=[])
    return result,data
