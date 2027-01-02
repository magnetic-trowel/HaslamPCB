# SPDX-License-Identifier: GPL-3.0-or-later
"""R20 registration. Use a fresh process and the R19 assessor for all study stages."""
from pathlib import Path
import runpy
import sys

campaign=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(campaign/"r19"))
import grade19 as primary

PLAN="8186a0b1e9f9cf6a6af3122690f36d6efa90b7e27334c6e2212b943be4fe49c4"
HEADER="7f7dd8fc2438c86049d0ebb491ba5e5204a60e9e4d6a1c778a3f8af0085262cb"
CONTROL="e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c"
TREATMENT="01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300"
EDITOR="9c1c740ad6f531654e42a20d8c3a7c934cf6fa691f3a16cb8511d67c54cec927"
RETURN_EDITOR="1a54740ca94be6c16642ee2e39f01982f351a152cd52ccc9e8fef04fe37f01df"
BOARDS=("atten","balancer","indicators","modem","radio")
SEEDS=(37217,81533)

# Bind the registration before importing consumers. No numerical code, support
# order, uncertainty, geometry or acceptance criteria are replaced.
primary.PLAN=PLAN
primary.HEADER=HEADER
primary.CONTROL=CONTROL
primary.TREATMENT=TREATMENT
import grade_copper as copper
copper.BOARDS=BOARDS
copper.SEEDS=SEEDS
copper.ARMS=tuple(p+s for p in copper.PARENTS for s in ("","combined","balanced","guarded"))
copper.WHEELS={a:EDITOR for a in copper.ARMS if a not in copper.PARENTS}

def main():
    command=sys.argv[1]
    if command in ("primary","inventory"):
        primary.main(control_label="R19",treatment_label="R20")
    elif command in ("copper","return"):
        _,_,work,out,board,seal=sys.argv
        if board not in BOARDS:
            raise ValueError("unknown circuit")
        copper.run(Path(work).resolve(),Path(out).resolve(),board,seal,workers=3,
                   return_wheel=RETURN_EDITOR if command=="return" else None)
    elif command in ("pool","coverage","join"):
        sys.argv.pop(1)
        if command=="coverage":
            sys.argv.extend(["--materialized",str(Path(__file__).with_name("grade_novel.py"))])
        runpy.run_path(str(campaign/"r19"/("grade_"+command+".py")),run_name="__main__")
    else:
        raise ValueError("unknown operation")


if __name__=="__main__":
    main()
