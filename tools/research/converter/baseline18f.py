# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M18e control on the same generated 1.80 V brief."""
from sys import argv
from pathlib import Path
from cell18d import normalize,read,save,run,timed
from audit18d import run as audit

if __name__=='__main__':
    base = Path(argv[1])/'cell'
    s = normalize(read(Path('cell18f.json')))
    count,workers,seed = map(int,argv[2:])
    _,clock = timed(lambda:run(base,s,count,workers,seed))
    save(base/'clock.json',clock)
    audit(base,workers)
