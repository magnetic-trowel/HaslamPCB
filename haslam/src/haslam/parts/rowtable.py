# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What haslam.parts.generic reads from the full records of a class, without parsing them: the tables tables/<class>.json.

`python -m haslam.parts index` writes them. The first line of each holds the digests of what it came from (`digests`): of every record of the
class, byte for byte, and of the code that reads them, and of the table's own other lines. `read` compares all three before it gives a number: a table that does not match is not used,
the caller reads the records, which takes some seconds, and a warning says so. A line for each row follows, as [shape, values, of]: the shape
names the row's facts (the second line lists the shapes), `of` those facts that another record stands for."""
from functools import lru_cache
from hashlib import sha256
from inspect import getsource
from pathlib import Path
import json
import warnings

from . import library
from .board import plain

DIR = Path(__file__).resolve().parent/'tables'
CODE = ('generic.py','packages.py','rowtable.py')          # what the rows are made with, and of two more modules a function (_code)
HOW = 'python -m haslam.parts index'


def _digest(named):
    h = sha256()
    for name,data in named:
        h.update(f'{name}\0{len(data)}\0'.encode()+data)
    return h.hexdigest()


@lru_cache(maxsize=1)
def _code():
    return _digest([(n,Path(__file__).with_name(n).read_bytes()) for n in CODE]+[(f.__qualname__,getsource(f).encode()) for f in (library.load,plain)])


def digests(kind,root=library.ROOT):
    """{'records', 'code'}: the SHA-256 of the names and bytes of a class's records, and of the code that reads them."""
    return dict(records=_digest((p.name,p.read_bytes()) for p in sorted((Path(root)/kind).glob('*.json'))),code=_code())


def build(kind,rows,called=None,root=library.ROOT):
    """The text of a class's table for its rows (haslam.parts.generic.rows) and, of the inductors, the words that their records use (_called)."""
    line = lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    shapes,out = {},[]
    for r in rows:
        k = shapes.setdefault((tuple(q for q in r if q!='of'),tuple(r['of'])),len(shapes))
        out.append([k,[v for q,v in r.items() if q!='of'],{q:v for q,v in r['of'].items() if v is not None}])
    body = '\n'.join(map(line,(list(shapes),*out)))+'\n'
    text = line(dict(digests(kind,root),lines=_digest([('',body.encode())]),called=called))+'\n'+body
    if repr(_rows(text))!=repr(_plain(rows)):
        raise ValueError(f'{kind}: the table does not give the rows back')
    return text


def _plain(rows):
    """The rows with `of` last, as _rows gives them."""
    return [{**{q:v for q,v in r.items() if q!='of'},'of':r['of']} for r in rows]


def _rows(text):
    _,shapes,*rows = map(json.loads,text.splitlines())
    out = []
    for k,values,of in rows:
        facts,all_of = shapes[k]
        out.append(dict(zip(facts,values),of={q:of.get(q) for q in all_of}))
    return out


def _state(kind,root):
    """(the table's text, None), or (None, why it is not used)."""
    path = DIR/f'{kind}.json'
    if not path.exists():
        return None,'there is none'
    try:
        text = path.read_text(encoding='utf-8')
        first,body = text.split('\n',1)
        head = dict(json.loads(first))
    except (ValueError,TypeError):
        return None,'it cannot be read'
    if head.get('lines')!=_digest([('',body.encode())]):
        return None,'its lines are not those it was written with'
    old = [f'the {q}' for q,d in digests(kind,root).items() if head.get(q)!=d]
    return (None,f"{' and '.join(old)} changed since") if old else (text,None)


def read(kind,root=library.ROOT):
    """(rows, called) of a class from its table; None where it does not match the records and the code of today, which is said, or where `root` is
    another library, which has none."""
    if Path(root)!=library.ROOT:
        return None
    text,why = _state(kind,root)
    if why:
        warnings.warn(f'table parts/tables/{kind}.json is not used: {why}. The records are read instead, which is slower: run `{HOW}`',RuntimeWarning,stacklevel=2)
        return None
    return _rows(text),json.loads(text[:text.index('\n')])['called']
