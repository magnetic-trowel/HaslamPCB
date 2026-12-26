# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run the converter engine outside the host process. Emit a recipe, never a fabrication board."""
from pathlib import Path
import json
import sys


def synthesize(spec, dest):
    from campaign18g import run, require, save, PARTS
    from choices18g import choices
    from haslam.board.kicad_file import load
    from haslam.stage.converter import template

    allowed = {'profile', 'first_ref', 'stack', 'minimum_mm', 'layouts', 'workers', 'seed',
               'controller', 'objective', 'engine'}
    require(isinstance(spec, dict) and not set(spec)-allowed, 'unknown power.json keys')
    first = spec.get('first_ref', 1)
    stack = spec.get('stack', 'jlc2')
    version = spec.get('engine', 'M18i')
    require(type(first) is int and first > 0 and stack in ('heavy', 'standard', 'jlc2'), 'invalid references or stack')
    require(version in ('M18h', 'M18i'), 'unknown converter engine')
    require('profile' in spec, 'supply an M18g profile')
    budget = [spec.get(k, default) for k,default in [('layouts',68),('workers',1),('seed',0)]]
    require(all(type(n) is int for n in budget), 'integer layouts, workers and seed required')
    base = dest/'search'
    run(spec['profile'],base,*budget,spec.get('minimum_mm',.2),acceleration=2 if version=='M18h' else 5,
        stack=stack,controller=spec.get('controller'))
    report = choices(base,1,spec.get('objective','inverse_hours'))
    winner = report['choices'][0]
    path = base/'selected'/winner['board']
    a = PARTS[winner['design']['part']]
    recipe = template(load(path),first)
    recipe.update(profile=spec['profile'],clock_MHz=a['clock_MHz'],source=a['source'],
                  selection=report,engine=version,release=False)
    from haslam.physics.coverage import check_recipe
    check_recipe(recipe)
    save(dest/'recipe.json',recipe)
    bom = ', '.join(f"{part['ref']}={part['value']}" for part in recipe['parts'].values())
    print(f"{bom}. {report['available']} choices, research estimate only",flush=True)


def bind_host(board, recipe, dest):
    from haslam.board.kicad_file import load
    from haslam.stage.converter import bind
    from haslam.physics.coverage import check_recipe
    data = json.loads(recipe.read_text(encoding='utf8'))
    check_recipe(data)
    module = bind(load(board), data)
    # The host's intent initially uses the controller ID. Normalize it to the
    # discovered switch-pin cell once the actual board exists.
    intent = board.with_suffix('.haslam_intent.json')
    if intent.exists():
        doc = json.loads(intent.read_text(encoding='utf8'))
        cells = doc['facts']['cells']
        src = module['source']
        old = 'cell:buck:'+src['anchor']
        key = src['cell']
        if key != old and old in cells:
            if key in cells:
                raise ValueError('duplicate converter operating facts')
            cells[key] = cells.pop(old)
            intent.write_text(json.dumps(doc,indent=1)+'\n',encoding='utf8')
        if key not in cells:
            raise ValueError('missing converter operating facts '+key)
    from haslam.stage.battery_host import deck
    generated=board.with_suffix('.synth-power.json')
    if board.with_suffix('.power.json').is_file():
        if generated.exists():
            raise ValueError("ambiguous explicit and synthesized power models")
    else:
        generated.write_text(json.dumps(deck(data,module),indent=2),encoding='utf8')
    dest.mkdir(exist_ok=True)
    (dest/'buck.module.json').write_text(json.dumps(module),encoding='utf8')


if __name__=='__main__' and sys.argv[1]=='--bind':
    bind_host(*map(Path,sys.argv[2:]))
elif __name__=='__main__':
    synthesize(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')),Path(sys.argv[2]))
