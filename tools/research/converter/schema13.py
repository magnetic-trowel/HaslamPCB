# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""JSON Schema for authoring. The offline checker adds cross-record semantics."""
from registry import RECORDS,VERSION,UNITS,FAMILIES,FEATURES,ROLES,GRADES,OWNERS

TEXT = dict(type='string',minLength=1)
NUMBER = dict(type='number')
SHA = dict(type='string',pattern='^[0-9a-f]{64}$')


def obj(required,**fields):
    return dict(type='object',properties=fields,required=list(required),additionalProperties=False)


def row(kind,**fields):
    return obj(RECORDS[kind],**({k:TEXT for k in RECORDS[kind]}|fields))


def ref(name):
    return {'$ref':'#/$defs/'+name}


def items(value=TEXT):
    return dict(type='array',items=value)


def keyed(value):
    return dict(type='object',additionalProperties=value,propertyNames=TEXT)


def schema():
    common = dict(state=dict(enum=['published','measured','digitized']),grade=dict(enum=GRADES),
                  conditions=dict(anyOf=[TEXT,dict(type='object',minProperties=1)]),
                  method=TEXT,uncertainty=TEXT,dependencies={},original={},tolerance={})
    scalar = row('fact',**common,unit=TEXT,value=dict(anyOf=[TEXT,NUMBER]),min=NUMBER,typ=NUMBER,max=NUMBER)
    scalar['required'].append('value')
    table = row('fact',**common,columns=items(),rows=items(items(NUMBER)))
    table['required'].extend(['columns','rows','method','uncertainty'])
    missing = obj(['state','gap'],state=dict(enum=['unavailable','conflict']),gap=TEXT)
    exempt = obj(['state','reason'],state=dict(const='not_applicable'),reason=TEXT)
    facts = keyed(ref('fact'))
    req = {k:obj(['quote','value'],quote=TEXT,unit=dict(const=u),
                 value=(dict(items(NUMBER),minItems=2,maxItems=2) if k=='vin_V' else NUMBER))
           for k,u in UNITS.items()}
    for k in ('controller','topology','other'):
        req[k] = obj(['quote','value'],quote=TEXT,value=TEXT)
    defs = dict(fact=dict(oneOf=[scalar,ref('table'),missing,exempt]),table=table,
                port=row('port',direction=dict(enum=['input','output']),polarity=dict(enum=['positive','negative'])),
                scenario=row('scenario',vin_V=NUMBER,vout_V=NUMBER,current_A=NUMBER,power_W=NUMBER),
                request=row('request',schema=dict(const=VERSION),id=SHA,
                    requirements=obj(['vin_V','vout_nominal_V'],**req),
                    ports=keyed(ref('port')),scenarios=keyed(ref('scenario')),
                    profile_models=keyed(obj(['basis'],basis=TEXT,peak_floor_A=NUMBER,burst_count=dict(type='integer'),
                        wake_nJ=NUMBER,reverse_limit_A=NUMBER,loss_model=keyed(dict(items(NUMBER),minItems=3,maxItems=3)))),
                    operating_profile=items(obj(['fraction','power_W'],fraction=NUMBER,power_W=NUMBER,vin_V=NUMBER,standby_A=NUMBER)),
                    assumptions=items(),questions=items(),preferences=items()),
                source=row('source',sha256=SHA,type=TEXT,license=TEXT),
                gap=row('gap',owner=dict(enum=OWNERS),searched=items()),
                part=dict(oneOf=[row('part',roles=items(dict(enum=ROLES)),facts=facts),
                    obj(['mpn','library_digest'],mpn=TEXT,library_digest=SHA)]),
                application=dict(oneOf=[row('application',family=dict(enum=FAMILIES),
                    companions=items(),features=items(dict(enum=FEATURES)),facts=facts),
                    obj(['controller','family','library_digest'],controller=TEXT,
                        family=dict(enum=['buck','boost','buck_boost']),library_digest=SHA)]),
                review=row('review',digest=SHA,limitations=items()))
    packet = obj(['request','parts','applications','sources','gaps'],request=ref('request'),
                 parts=keyed(ref('part')),applications=keyed(ref('application')),
                 sources=keyed(ref('source')),gaps=keyed(ref('gap')))
    return packet|{'$schema':'https://json-schema.org/draft/2020-12/schema','$defs':defs,
                   'title':VERSION}
