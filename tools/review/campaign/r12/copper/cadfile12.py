# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable request transport for the unchanged local KiCad editor."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def read_edit(path, expected, pairs):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=expected:
        raise ValueError("saved request changed")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=pairs)


def apply(source,destination,path,expected,editor):
    request=read_edit(path,expected,editor.unique)
    editor.edit(source,destination,request)


if __name__=="__main__":
    module,source,destination,path,expected=sys.argv[1:]
    sys.path.insert(0,str(Path(module).resolve().parent))
    import cad
    if Path(cad.__file__).resolve()!=Path(module).resolve():
        raise ValueError("wrong local CAD module")
    apply(source,destination,path,expected,cad)
