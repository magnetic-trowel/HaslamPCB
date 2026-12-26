# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Incremental field extraction across generations of battery buck layouts."""
from pathlib import Path
from sys import argv
from campaign18g import timed,run,read,save


if __name__=='__main__':
    out = Path(argv[2])
    keys,clock = timed(lambda:run(read(Path(argv[1])),out,*map(int,argv[3:6]),float(argv[6]),acceleration=5))
    save(out/'clock.json',clock)
    print(keys[0],clock)
